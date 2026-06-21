#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <sys/stat.h>
#include <unistd.h>

#if defined(__APPLE__)
#include <sys/sysctl.h>
#endif

namespace {

struct SmokeTestResult {
    bool passed = false;
    std::string path;
    std::string error;
};

std::string json_escape(const std::string& value) {
    std::ostringstream escaped;
    escaped << std::hex << std::setfill('0');

    for (const unsigned char ch : value) {
        switch (ch) {
            case '"':
                escaped << "\\\"";
                break;
            case '\\':
                escaped << "\\\\";
                break;
            case '\b':
                escaped << "\\b";
                break;
            case '\f':
                escaped << "\\f";
                break;
            case '\n':
                escaped << "\\n";
                break;
            case '\r':
                escaped << "\\r";
                break;
            case '\t':
                escaped << "\\t";
                break;
            default:
                if (ch < 0x20) {
                    escaped << "\\u" << std::setw(4) << static_cast<int>(ch);
                } else {
                    escaped << static_cast<char>(ch);
                }
                break;
        }
    }

    return escaped.str();
}

std::string errno_message(const std::string& prefix) {
    std::ostringstream message;
    message << prefix << ": " << std::strerror(errno);
    return message.str();
}

int64_t sysconf_value(int name) {
    errno = 0;
    const long value = sysconf(name);
    if (value < 0) {
        return -1;
    }
    return static_cast<int64_t>(value);
}

int64_t get_page_size() {
#if defined(_SC_PAGESIZE)
    return sysconf_value(_SC_PAGESIZE);
#elif defined(_SC_PAGE_SIZE)
    return sysconf_value(_SC_PAGE_SIZE);
#else
    return -1;
#endif
}

int64_t get_memory_total_kb(int64_t page_size) {
    if (page_size <= 0) {
        return -1;
    }

#if defined(_SC_PHYS_PAGES)
    const int64_t physical_pages = sysconf_value(_SC_PHYS_PAGES);
    if (physical_pages > 0) {
        return (physical_pages * page_size) / 1024;
    }
#endif

#if defined(__APPLE__)
    uint64_t memory_bytes = 0;
    size_t memory_size = sizeof(memory_bytes);
    if (sysctlbyname("hw.memsize", &memory_bytes, &memory_size, nullptr, 0) == 0) {
        return static_cast<int64_t>(memory_bytes / 1024);
    }
#endif

    return -1;
}

std::string temp_dir() {
    const char* candidates[] = {
        std::getenv("TMPDIR"),
        std::getenv("TMP"),
        std::getenv("TEMP"),
        "/tmp",
    };

    for (const char* candidate : candidates) {
        if (candidate != nullptr && candidate[0] != '\0') {
            return candidate;
        }
    }

    return "/tmp";
}

bool is_directory(const std::string& path) {
    struct stat info {};
    return stat(path.c_str(), &info) == 0 && S_ISDIR(info.st_mode);
}

SmokeTestResult run_write_test(const std::string& directory) {
    SmokeTestResult result;

    if (!is_directory(directory)) {
        result.error = "temp directory is not accessible";
        return result;
    }

    std::string pattern = directory;
    if (!pattern.empty() && pattern.back() != '/') {
        pattern += '/';
    }
    pattern += "cpp_diag_write_test_XXXXXX";

    std::string mutable_pattern = pattern;
    const int fd = mkstemp(&mutable_pattern[0]);
    result.path = mutable_pattern;
    if (fd < 0) {
        result.error = errno_message("mkstemp failed");
        return result;
    }

    const std::string payload = "cpp_diag_write_read_smoke_test\n";
    const ssize_t written = write(fd, payload.data(), payload.size());
    if (written < 0 || static_cast<size_t>(written) != payload.size()) {
        result.error = written < 0 ? errno_message("write failed") : "short write";
        close(fd);
        std::remove(result.path.c_str());
        return result;
    }

    if (close(fd) != 0) {
        result.error = errno_message("close failed");
        std::remove(result.path.c_str());
        return result;
    }

    std::ifstream input(result.path);
    if (!input) {
        result.error = "readback open failed";
        std::remove(result.path.c_str());
        return result;
    }

    std::ostringstream readback;
    readback << input.rdbuf();
    input.close();

    if (readback.str() != payload) {
        result.error = "readback content mismatch";
        std::remove(result.path.c_str());
        return result;
    }

    if (std::remove(result.path.c_str()) != 0) {
        result.error = errno_message("delete failed");
        return result;
    }

    result.passed = true;
    return result;
}

void print_json(int64_t cpu_count,
                int64_t page_size,
                int64_t memory_total_kb,
                const std::string& directory,
                const SmokeTestResult& write_test,
                const std::string& diagnostic_status,
                const std::string& error) {
    std::cout
        << "{"
        << "\"cpu_count\":" << cpu_count << ","
        << "\"page_size\":" << page_size << ","
        << "\"memory_total_kb\":" << memory_total_kb << ","
        << "\"temp_dir\":\"" << json_escape(directory) << "\","
        << "\"write_test\":{"
        << "\"status\":\"" << (write_test.passed ? "pass" : "fail") << "\","
        << "\"path\":\"" << json_escape(write_test.path) << "\","
        << "\"error\":\"" << json_escape(write_test.error) << "\""
        << "},"
        << "\"diagnostic_status\":\"" << json_escape(diagnostic_status) << "\"";

    if (!error.empty()) {
        std::cout << ",\"error\":\"" << json_escape(error) << "\"";
    }

    std::cout << "}" << std::endl;
}

}  // namespace

int main() {
    const int64_t cpu_count = sysconf_value(_SC_NPROCESSORS_ONLN);
    const int64_t page_size = get_page_size();
    const int64_t memory_total_kb = get_memory_total_kb(page_size);
    const std::string directory = temp_dir();
    const SmokeTestResult write_test = run_write_test(directory);

    std::string error;
    if (cpu_count <= 0) {
        error = "cpu_count unavailable";
    } else if (page_size <= 0) {
        error = "page_size unavailable";
    } else if (memory_total_kb <= 0) {
        error = "memory_total_kb unavailable";
    } else if (!write_test.passed) {
        error = write_test.error.empty() ? "write_test failed" : write_test.error;
    }

    const bool passed = error.empty();
    print_json(
        cpu_count,
        page_size,
        memory_total_kb,
        directory,
        write_test,
        passed ? "pass" : "fail",
        error);

    return passed ? 0 : 1;
}
