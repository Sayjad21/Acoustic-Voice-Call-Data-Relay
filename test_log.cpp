#include <iostream>
#include <string>
void logToFile(const std::string& msg) {
    FILE* f = fopen("/home/tawhidumar/acoustic_relay.log", "a");
    if (f) {
        fprintf(f, "%s\n", msg.c_str());
        fclose(f);
    }
}
int main() {
    logToFile("Test log!");
    return 0;
}
