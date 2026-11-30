/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <cups/cups.h>
#include <qpdf/QPDF.hh>
#include <qpdf/QPDFPageDocumentHelper.hh>
#include <qpdf/QPDFWriter.hh>

#include <cerrno>
#include <charconv>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>
#include <system_error>
#include <unistd.h>
#include <vector>

namespace {
constexpr char upstream[] = "/usr/lib/cups/filter/pdftopdf";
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

void write_selected_pdf(FILE* output, const char* filename, const std::vector<Range>& ranges)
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
        throw std::runtime_error("no PDF input pages selected");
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
}

[[noreturn]] void delegate(char** arguments)
{
    arguments[0] = const_cast<char*>(upstream);
    execv(upstream, arguments);
    system_failure("start system pdftopdf");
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
        if (!ranges || !nup || !imposes_multiple_pages(nup))
            delegate(argv);

        auto selection = parse_ranges(ranges);
        File output = temporary_file();
        write_selected_pdf(output.get(), argc == 7 ? argv[6] : nullptr, selection);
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
