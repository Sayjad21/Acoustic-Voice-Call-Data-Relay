cmake_minimum_required(VERSION 3.16)
project(AcousticRelay CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)

# The plugin SDK headers this target needs (plugin/mediahandler.h,
# plugin/jamiplugin.h, plugin/streamdata.h, plugin/observer.h) are not vendored
# in this repo — they live in a jami-daemon checkout. Point this at one:
#   cmake -S jami_plugin -B build -DJAMI_DAEMON_SRC=/path/to/jami-daemon
# or export JAMI_DAEMON_SRC in the environment before configuring.
if(NOT JAMI_DAEMON_SRC)
    if(DEFINED ENV{JAMI_DAEMON_SRC})
        set(JAMI_DAEMON_SRC "$ENV{JAMI_DAEMON_SRC}")
    else()
        message(FATAL_ERROR
            "JAMI_DAEMON_SRC is not set. Pass -DJAMI_DAEMON_SRC=/path/to/jami-daemon "
            "(a checkout containing src/plugin/mediahandler.h) or set the "
            "JAMI_DAEMON_SRC environment variable.")
    endif()
endif()

if(NOT EXISTS "${JAMI_DAEMON_SRC}/src/plugin/mediahandler.h")
    message(FATAL_ERROR
        "JAMI_DAEMON_SRC (${JAMI_DAEMON_SRC}) doesn't look like a jami-daemon checkout: "
        "src/plugin/mediahandler.h not found under it.")
endif()

find_package(PkgConfig REQUIRED)
pkg_check_modules(AVUTIL REQUIRED IMPORTED_TARGET libavutil)

# libcorrect (Reed-Solomon FEC, used by acoustic_relay/fec.h) has no pkg-config
# file and isn't packaged by apt — built from https://github.com/quiet/libcorrect
# and installed to /usr/local. AcousticRelay builds as a SHARED library, so the
# linker doesn't require these symbols to resolve at link time (only .so rules
# apply, unlike executables) -- omitting this link succeeds silently at build
# time and only fails later as an "undefined symbol" error when the daemon
# dlopen()s the plugin. find_library so this still works if libcorrect ever
# lands somewhere other than /usr/local/lib.
find_library(CORRECT_LIBRARY correct REQUIRED)

add_library(AcousticRelay SHARED
    main.cpp
    mediaHandler/AcousticRelayMediaHandler.cpp
)

# Quoted #include resolution also searches the including file's own directory,
# so this one path covers "plugin/mediahandler.h" from main.cpp/AcousticRelayMediaHandler.h
# as well as mediahandler.h's own sibling includes ("streamdata.h", "observer.h").
target_include_directories(AcousticRelay PRIVATE
    "${JAMI_DAEMON_SRC}/src"
)

target_link_libraries(AcousticRelay PRIVATE PkgConfig::AVUTIL ${CORRECT_LIBRARY})

# observer.h (pulled in via plugin/mediahandler.h) guards its "#include logger.h"
# behind "#ifndef __DEBUG__", with a comment saying __DEBUG__ is meant to be
# defined on plugin builds specifically to skip that daemon-internal header —
# without it, JAMI_ERROR()/logger.h (not part of the plugin SDK) would be pulled in.
target_compile_definitions(AcousticRelay PRIVATE __DEBUG__)

# manifest.json's "id" is "AcousticRelay" -> daemon expects to find lib<id>.<so|dylib|dll>
# at the plugin root (see PluginUtils::parseManifestFile's soPath computation in
# jamipluginmanager.cpp: rootPath + LIB_PREFIX + id + LIB_TYPE). CMake's default
# lib<target>.so naming on Linux/macOS matches this exactly; MODULE/PREFIX overrides
# aren't needed there. Only Windows needs the prefix forced on.
set_target_properties(AcousticRelay PROPERTIES
    OUTPUT_NAME "AcousticRelay"
)
if(WIN32)
    set_target_properties(AcousticRelay PROPERTIES PREFIX "lib")
endif()

# --- .jpl packaging ---
# A .jpl is just manifest.json + preferences.json + lib<id>.<ext> zipped together,
# flat (no per-platform subdirectory) — confirmed against the soPath computation
# above; there's no nesting in how the daemon resolves it.
set(JPL_STAGE_DIR "${CMAKE_BINARY_DIR}/jpl_stage")
set(JPL_OUTPUT "${CMAKE_BINARY_DIR}/AcousticRelay.jpl")

add_custom_command(TARGET AcousticRelay POST_BUILD
    COMMAND ${CMAKE_COMMAND} -E make_directory "${JPL_STAGE_DIR}"
    COMMAND ${CMAKE_COMMAND} -E copy
            "$<TARGET_FILE:AcousticRelay>"
            "${JPL_STAGE_DIR}/$<TARGET_FILE_NAME:AcousticRelay>"
    COMMAND ${CMAKE_COMMAND} -E copy
            "${CMAKE_CURRENT_SOURCE_DIR}/manifest.json"
            "${JPL_STAGE_DIR}/manifest.json"
    COMMAND ${CMAKE_COMMAND} -E copy
            "${CMAKE_CURRENT_SOURCE_DIR}/preferences.json"
            "${JPL_STAGE_DIR}/preferences.json"
    COMMAND ${CMAKE_COMMAND} -E chdir "${JPL_STAGE_DIR}"
            ${CMAKE_COMMAND} -E tar cf "${JPL_OUTPUT}" --format=zip .
    COMMENT "Packaging ${JPL_OUTPUT}"
    VERBATIM
)
