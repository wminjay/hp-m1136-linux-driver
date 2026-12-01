/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <cups/cups.h>
#include <qpdf/QPDF.hh>
#include <qpdf/QPDFExc.hh>
#include <qpdf/QPDFPageDocumentHelper.hh>
#include <qpdf/QPDFWriter.hh>

#include <array>
#include <cerrno>
#include <charconv>
#include <csignal>
#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <system_error>
#include <unistd.h>
#include <vector>

namespace {
constexpr char upstream[] = "/usr/lib/cups/filter/pdftopdf";
constexpr size_t render_token_size = 32;
using File = std::unique_ptr<FILE, decltype(&std::fclose)>;

[[noreturn]] void system_failure(const char* operation)
{
    throw std::system_error(errno, std::generic_category(), operation);
}

struct Options {
    explicit Options(const char* arguments) : count(cupsParseOptions(arguments, 0, &values)) {}
    ~Options() { cupsFreeOptions(count, values); }

    const char* get(const char* name) const { return cupsGetOption(name, count, values); }

    std::string without_ranges()
    {
        count = cupsRemoveOption("page-ranges", count, &values);
        std::string arguments;
        for (int index = 0; index < count; ++index) {
            arguments += values[index].name;
            arguments += "=\"";
            for (char byte : std::string_view(values[index].value)) {
                if (byte == '\\' || byte == '"')
                    arguments += '\\';
                arguments += byte;
            }
            arguments += "\" ";
        }
        return arguments;
    }

    cups_option_t* values = nullptr;
    int count;
};

struct Range {
    int first;
    int last;
};

int page_number(std::string_view field)
{
    int number = 0;
    auto result = std::from_chars(field.data(), field.data() + field.size(), number);
    if (result.ec != std::errc{} || result.ptr != field.data() + field.size() || number < 1)
        throw std::runtime_error("invalid PDF page-ranges");
    return number;
}

bool imposes_multiple_pages(std::string_view number_up)
{
    return number_up == "2" || number_up == "4" || number_up == "6" ||
           number_up == "9" || number_up == "16";
}

std::vector<Range> parse_ranges(std::string_view text)
{
    std::vector<Range> ranges;
    for (;;) {
        auto comma = text.find(',');
        auto field = text.substr(0, comma);
        auto dash = field.find('-');
        int first = page_number(field.substr(0, dash));
        int last = dash == std::string_view::npos ? first : page_number(field.substr(dash + 1));
        if (last < first || (!ranges.empty() && ranges.back().last >= first))
            throw std::runtime_error("PDF page-ranges must be ascending and non-overlapping");
        ranges.push_back({first, last});
        if (comma == std::string_view::npos)
            return ranges;
        text.remove_prefix(comma + 1);
    }
}

File temporary_file()
{
    char path[4096];
    int descriptor = cupsTempFd(path, sizeof(path));
    if (descriptor < 0)
        system_failure("create temporary PDF");
    if (unlink(path) < 0) {
        int saved_errno = errno;
        close(descriptor);
        errno = saved_errno;
        system_failure("unlink temporary PDF");
    }
    FILE* stream = fdopen(descriptor, "w+b");
    if (!stream) {
        int saved_errno = errno;
        close(descriptor);
        errno = saved_errno;
        system_failure("open temporary PDF stream");
    }
    return File(stream, std::fclose);
}

std::array<unsigned char, render_token_size> read_render_token(const char* path)
{
    std::array<unsigned char, render_token_size> token{};
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0)
        system_failure("open private PDF render token");
    struct stat info {};
    bool valid = fstat(fd, &info) == 0 && S_ISREG(info.st_mode) && info.st_uid == 0 &&
        (info.st_mode & 07777) == 0640 && info.st_size == static_cast<off_t>(token.size()) &&
        read(fd, token.data(), token.size()) == static_cast<ssize_t>(token.size());
    close(fd);
    if (!valid)
        throw std::runtime_error("invalid private PDF render token");
    return token;
}

File spool_input(const char* token_path, bool& verified_gzip)
{
    File file = temporary_file();
    auto store = [&](const void* data, size_t size) {
        if (std::fwrite(data, 1, size, file.get()) != size)
            system_failure("write temporary PDF input");
    };
    bool framed = false;
    uint64_t remaining = 0;
    if (token_path) {
        // An ordinary pipe reaching EOF is not proof of successful conversion.
        // The private gzip filter frames its payload only after validating every member.
        char magic[4];
        size_t size = std::fread(magic, 1, sizeof(magic), stdin);
        framed = size == sizeof(magic) && std::memcmp(magic, "M13G", sizeof(magic)) == 0;
        if (framed) {
            std::array<unsigned char, render_token_size> token{};
            unsigned char length[8];
            if (std::fread(token.data(), 1, token.size(), stdin) != token.size() ||
                std::fread(length, 1, sizeof(length), stdin) != sizeof(length) ||
                token != read_render_token(token_path))
                throw std::runtime_error("invalid private gzip PDF header");
            for (unsigned char byte : length)
                remaining = (remaining << 8) | byte;
        } else {
            store(magic, size);
        }
    }
    unsigned char buffer[64 * 1024];
    while (size_t size = std::fread(buffer, 1, sizeof(buffer), stdin)) {
        if (framed) {
            if (size > remaining)
                throw std::runtime_error("private gzip PDF exceeds declared length");
            remaining -= size;
        }
        store(buffer, size);
    }
    if (std::ferror(stdin))
        system_failure("read PDF input");
    if (framed && remaining != 0)
        throw std::runtime_error("truncated private gzip PDF");
    if (std::fflush(file.get()) != 0 || std::fseek(file.get(), 0, SEEK_SET) != 0)
        system_failure("rewind temporary PDF input");
    verified_gzip = framed;
    return file;
}

bool write_selected_pdf(FILE* output, const char* filename, FILE* input, const std::vector<Range>& ranges)
{
    QPDF pdf;
    if (input) {
        if (std::fseek(input, 0, SEEK_SET) != 0)
            system_failure("rewind PDF input for selection");
        pdf.processFile("PDF job input", input, false);
    } else {
        pdf.processFile(filename);
    }
    // Match Bookworm pdftopdf and carry the original encryption through selection.
    if (!pdf.allowPrintHighRes() && !pdf.allowPrintLowRes())
        throw std::runtime_error("PDF does not permit printing");

    QPDFPageDocumentHelper document(pdf);
    const auto pages = document.getAllPages();
    if (pages.empty() || static_cast<size_t>(ranges.front().first) > pages.size())
        return false;
    auto range = ranges.rbegin();
    for (size_t page = pages.size(); page != 0; --page) {
        while (range != ranges.rend() && page < static_cast<size_t>(range->first))
            ++range;
        if (range == ranges.rend() || page > static_cast<size_t>(range->last))
            document.removePage(pages[page - 1]);
    }
    QPDFWriter writer(pdf, "selected PDF job input", output, false);
    writer.setPreserveEncryption(true);
    writer.write();
    if (std::fflush(output) != 0)
        system_failure("flush selected PDF");
    return true;
}

[[noreturn]] void delegate(char** arguments)
{
    arguments[0] = const_cast<char*>(upstream);
    execv(upstream, arguments);
    system_failure("start system pdftopdf");
}

[[noreturn]] void delegate_spool(char** arguments, char* options, FILE* source)
{
    int fd = fileno(source);
    if (fcntl(fd, F_SETFD, 0) < 0)
        system_failure("pass PDF spool to system pdftopdf");
    auto path = "/proc/self/fd/" + std::to_string(fd);
    char* forwarded[] = {
        arguments[0], arguments[1], arguments[2], arguments[3], arguments[4], options, path.data(), nullptr
    };
    // Replacing this filter process lets CUPS cancel both preprocessing and composition.
    delegate(forwarded);
}

File open_regular_pdf(const char* filename)
{
    int fd = open(filename, O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0)
        return File(nullptr, std::fclose);
    FILE* stream = fdopen(fd, "rb");
    if (!stream) {
        close(fd);
        return File(nullptr, std::fclose);
    }
    File file(stream, std::fclose);
    struct stat info {};
    if (fstat(fd, &info) != 0 || !S_ISREG(info.st_mode))
        return File(nullptr, std::fclose);
    return file;
}

bool is_verified_empty(FILE* file, int first_page)
{
    if (!file || first_page == 1)
        return false;
    if (std::fseek(file, 0, SEEK_SET) != 0)
        system_failure("rewind PDF for empty selection");
    try {
        QPDF pdf;
        pdf.setAttemptRecovery(false);
        pdf.setSuppressWarnings(true);
        pdf.processFile("PDF empty-selection input", file, false);
        const auto pages = QPDFPageDocumentHelper(pdf).getAllPages();
        return !pages.empty() && static_cast<size_t>(first_page) > pages.size() &&
            (pdf.allowPrintHighRes() || pdf.allowPrintLowRes()) && pdf.getWarnings().empty();
    } catch (const QPDFExc&) {
        // Keep ordinary delegation/recovery for inputs that cannot be attested.
        return false;
    }
}

void write_stdout(const void* data, size_t length)
{
    if (fwrite(data, 1, length, stdout) != length)
        system_failure("write PDF filter output");
}

void finish_stdout()
{
    if (fflush(stdout) == EOF)
        system_failure("flush PDF filter output");
}

void write_empty_receipt(const char* token_path)
{
    auto token = read_render_token(token_path);
    write_stdout("M13E", 4);
    write_stdout(token.data(), token.size());
    finish_stdout();
}

void confirm_delegated_empty(char** arguments, FILE* source, const char* token_path)
{
    // Stock pdftopdf can add pages during booklet imposition, even when the
    // requested page range falls outside the original page count.
    File stock_output = temporary_file();
    int source_fd = fileno(source);
    auto source_path = "/proc/self/fd/" + std::to_string(source_fd);
    pid_t parent = getpid();
    pid_t child = fork();
    if (child < 0)
        system_failure("start PDF selection confirmation");
    if (child == 0) {
        if (prctl(PR_SET_PDEATHSIG, SIGKILL) != 0 || getppid() != parent ||
            fcntl(source_fd, F_SETFD, 0) < 0 || dup2(fileno(stock_output.get()), STDOUT_FILENO) < 0)
            _exit(1);
        char* forwarded[] = {
            const_cast<char*>(upstream), arguments[1], arguments[2], arguments[3],
            arguments[4], arguments[5], source_path.data(), nullptr
        };
        execv(upstream, forwarded);
        _exit(1);
    }
    int status;
    while (waitpid(child, &status, 0) < 0) {
        if (errno != EINTR)
            system_failure("wait for PDF selection confirmation");
    }
    if (!WIFEXITED(status) || WEXITSTATUS(status) != 0)
        throw std::runtime_error("system pdftopdf could not confirm PDF selection");
    if (fseek(stock_output.get(), 0, SEEK_SET) != 0)
        system_failure("rewind PDF selection output");

    unsigned char buffer[64 * 1024];
    size_t size = fread(buffer, 1, sizeof(buffer), stock_output.get());
    if (ferror(stock_output.get()))
        system_failure("read PDF selection output");
    if (size == 0) {
        write_empty_receipt(token_path);
        return;
    }
    do {
        write_stdout(buffer, size);
        size = fread(buffer, 1, sizeof(buffer), stock_output.get());
    } while (size > 0);
    if (ferror(stock_output.get()))
        system_failure("read PDF selection output");
    finish_stdout();
}
} // namespace

int main(int argc, char** argv)
{
    try {
        const char* content_type = std::getenv("CONTENT_TYPE");
        const char* file_type = std::getenv("CUPS_FILETYPE");
        if ((argc != 6 && argc != 7) || !content_type || std::strcmp(content_type, "application/pdf") != 0 ||
            (file_type && std::strcmp(file_type, "document") != 0))
            delegate(argv);

        Options options(argv[5]);
        const char* nup = options.get("number-up");
        const char* ranges = options.get("page-ranges");
        const char* token_path = std::getenv("M1136_RENDER_TOKEN_FILE");
        bool native_selection = ranges && nup && imposes_multiple_pages(nup);
        bool private_document = token_path && file_type;
        bool verified_gzip = false;
        const char* filename = argc == 7 ? argv[6] : nullptr;
        File piped(nullptr, std::fclose);
        if (!filename && (private_document || native_selection))
            piped = spool_input(private_document ? token_path : nullptr, verified_gzip);
        auto delegate_original = [&]() {
            if (piped)
                delegate_spool(argv, argv[5], piped.get());
            delegate(argv);
        };
        bool can_attest = private_document && (filename || verified_gzip);
        if (!ranges || (!native_selection && !can_attest))
            delegate_original();

        std::vector<Range> selection;
        try {
            selection = parse_ranges(ranges);
        } catch (const std::runtime_error&) {
            if (!native_selection)
                delegate_original();
            throw;
        }
        auto empty_source = [&](File& opened) -> FILE* {
            if (!can_attest || selection.front().first == 1)
                return nullptr;
            if (filename)
                opened = open_regular_pdf(filename);
            FILE* source = filename ? opened.get() : piped.get();
            return is_verified_empty(source, selection.front().first) ? source : nullptr;
        };
        if (!native_selection) {
            File opened(nullptr, std::fclose);
            FILE* source = empty_source(opened);
            if (!source)
                delegate_original();
            confirm_delegated_empty(argv, source, token_path);
            return 0;
        }

        File output = temporary_file();
        if (!write_selected_pdf(output.get(), filename, piped.get(), selection)) {
            File opened(nullptr, std::fclose);
            if (!empty_source(opened))
                throw std::runtime_error("no PDF input pages selected");
            write_empty_receipt(token_path);
            return 0;
        }
        auto options_string = options.without_ranges();
        delegate_spool(argv, options_string.data(), output.get());
    } catch (const std::exception& error) {
        std::fprintf(stderr, "ERROR: PDF input-page selection: %s\n", error.what());
        return 1;
    }
}
