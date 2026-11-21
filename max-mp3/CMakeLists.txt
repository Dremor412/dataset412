# Construit mp3encode~ et mp3decode~ (Max 8 / 9, macOS universel et Windows 64 bits).
#
#   cmake -B build                       (télécharge max-sdk-base si absent)
#   cmake --build build --config Release
#
# Les externals arrivent dans max-mp3/externals/.
cmake_minimum_required(VERSION 3.19)

if (APPLE AND NOT CMAKE_OSX_ARCHITECTURES)
	set(CMAKE_OSX_ARCHITECTURES "x86_64;arm64" CACHE STRING "Architectures macOS" FORCE)
endif ()

project(max-mp3 C)

set(MAX_SDK_BASE_DIR "${CMAKE_CURRENT_SOURCE_DIR}/max-sdk-base" CACHE PATH "Dossier de max-sdk-base")

if (NOT EXISTS "${MAX_SDK_BASE_DIR}/script/max-pretarget.cmake")
	include(FetchContent)
	FetchContent_Declare(
		maxsdkbase
		GIT_REPOSITORY https://github.com/Cycling74/max-sdk-base.git
		GIT_TAG        c03a2922a2a8ff149165a1e2ea134e9321d6e202
		SOURCE_SUBDIR  pas-de-cmake   # on n'utilise que les en-têtes et les scripts
	)
	FetchContent_MakeAvailable(maxsdkbase)
	set(MAX_SDK_BASE_DIR "${maxsdkbase_SOURCE_DIR}" CACHE PATH "Dossier de max-sdk-base" FORCE)
endif ()

set(C74_LIBRARY_OUTPUT_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/externals")

add_subdirectory(source/projects/mp3encode_tilde)
add_subdirectory(source/projects/mp3decode_tilde)
