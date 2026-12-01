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

File spool_input()
{
    File file = temporary_file();
    unsigned char buffer[64 * 1024];
    while (size_t size = std::fread(buffer, 1, sizeof(buffer), stdin)) {
        if (std::fwrite(buffer, 1, size, file.get()) != size)
            system_failure("write temporary PDF input");
    }
    if (std::ferror(stdin))
        system_failure("read PDF input");
    if (std::fflush(file.get()) != 0 || std::fseek(file.get(), 0, SEEK_SET) != 0)
        system_failure("rewind temporary PDF input");
    return file;
}

bool write_selected_pdf(FILE* output, const char* filename, const std::vector<Range>& ranges)
{
    File spooled(nullptr, std::fclose);
    QPDF pdf;
    if (filename) {
        pdf.processFile(filename);
    } else {
        spooled = spool_input();
        pdf.processFile("PDF job input", spooled.get(), false);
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

File clean_empty_source(const char* filename, int first_page)
{
    if (first_page == 1)
        return File(nullptr, std::fclose);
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

    try {
        QPDF pdf;
        pdf.setAttemptRecovery(false);
        pdf.setSuppressWarnings(true);
        pdf.processFile(filename, file.get(), false);
        const auto pages = QPDFPageDocumentHelper(pdf).getAllPages();
        if (!pages.empty() && static_cast<size_t>(first_page) > pages.size() &&
            (pdf.allowPrintHighRes() || pdf.allowPrintLowRes()) && pdf.getWarnings().empty())
            return file;
    } catch (const QPDFExc&) {
        // Keep ordinary delegation/recovery for inputs that cannot be attested.
    }
    return File(nullptr, std::fclose);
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
    std::array<unsigned char, 4 + render_token_size> receipt{'M', '1', '3', 'E'};
    int fd = open(token_path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0)
        system_failure("open private PDF render token");
    struct stat info {};
    bool valid = fstat(fd, &info) == 0 && S_ISREG(info.st_mode) && info.st_uid == 0 &&
        (info.st_mode & 07777) == 0640 && info.st_size == render_token_size &&
        read(fd, receipt.data() + 4, render_token_size) == render_token_size;
    close(fd);
    if (!valid)
        throw std::runtime_error("invalid private PDF render token");
    write_stdout(receipt.data(), receipt.size());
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
        arguments[0] = const_cast<char*>(upstream);
        arguments[6] = source_path.data();
        execv(upstream, arguments);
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
        bool native_selection = nup && imposes_multiple_pages(nup);
        bool can_attest = token_path && argc == 7 && file_type;
        if (!ranges || (!native_selection && !can_attest))
            delegate(argv);

        std::vector<Range> selection;
        try {
            selection = parse_ranges(ranges);
        } catch (const std::runtime_error&) {
            if (!native_selection)
                delegate(argv);
            throw;
        }
        if (!native_selection) {
            File source = clean_empty_source(argv[6], selection.front().first);
            if (!source)
                delegate(argv);
            confirm_delegated_empty(argv, source.get(), token_path);
            return 0;
        }

        File output = temporary_file();
        if (!write_selected_pdf(output.get(), argc == 7 ? argv[6] : nullptr, selection)) {
            if (!can_attest || !clean_empty_source(argv[6], selection.front().first))
                throw std::runtime_error("no PDF input pages selected");
            write_empty_receipt(token_path);
            return 0;
        }
        auto options_string = options.without_ranges();
        int descriptor = fileno(output.get());
        if (fcntl(descriptor, F_SETFD, 0) < 0)
            system_failure("pass selected PDF to system pdftopdf");
        auto selected_path = "/proc/self/fd/" + std::to_string(descriptor);
        char* forwarded[] = {
            argv[0], argv[1], argv[2], argv[3], argv[4], options_string.data(), selected_path.data(), nullptr
        };
        // Replacing this filter process lets CUPS cancel both preprocessing and composition.
        delegate(forwarded);
    } catch (const std::exception& error) {
        std::fprintf(stderr, "ERROR: PDF input-page selection: %s\n", error.what());
        return 1;
    }
}
