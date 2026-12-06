cmake_minimum_required(VERSION 3.16)
project(timestretch LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 20)   # Bungee requiert C++20 (std::span) ; le reste est compatible
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()
set(CMAKE_CXX_FLAGS_RELEASE "-O3")

find_package(Threads REQUIRED)

# --- Rubber Band (build single-fichier, FFT + resampler integres) ---
add_library(rubberband_single STATIC
  vendor/rubberband/single/RubberBandSingle.cpp)
target_include_directories(rubberband_single PUBLIC
  vendor/rubberband
  vendor/rubberband/src)
# Silencieux : code tiers.
target_compile_options(rubberband_single PRIVATE -w)
target_link_libraries(rubberband_single PUBLIC Threads::Threads)

# --- Bungee (MPL-2.0) : pffft + sources Bungee en bibliotheques statiques ---
set(BUNGEE_DIR vendor/bungee)
add_library(pffft_bungee STATIC
  ${BUNGEE_DIR}/submodules/pffft/pffft.c
  ${BUNGEE_DIR}/submodules/pffft/fftpack.c)
target_compile_options(pffft_bungee PRIVATE -ffast-math -fno-finite-math-only -w)

add_library(bungee_lib STATIC)
file(GLOB BUNGEE_SRC ${CMAKE_CURRENT_SOURCE_DIR}/${BUNGEE_DIR}/src/*.cpp)
target_sources(bungee_lib PRIVATE ${BUNGEE_SRC})
target_include_directories(bungee_lib PUBLIC ${BUNGEE_DIR}
  PRIVATE ${BUNGEE_DIR}/submodules/eigen ${BUNGEE_DIR}/submodules/pffft)
target_compile_definitions(bungee_lib PRIVATE BUNGEE_VERSION="0.0.0-vendored" eigen_assert=assert)
target_compile_options(bungee_lib PRIVATE -fwrapv -w)
target_link_libraries(bungee_lib PRIVATE pffft_bungee)

# --- Coeur DSP partage ---
add_library(ts_core STATIC
  core/wav.cpp
  core/fft_lite.cpp
  core/resample.cpp
  core/spectral.cpp
  core/ts_engine.cpp
  core/engine_rubberband.cpp
  core/engine_pv.cpp
  core/engine_sms.cpp
  core/engine_bungee.cpp)
target_include_directories(ts_core PUBLIC core)
target_link_libraries(ts_core PUBLIC rubberband_single bungee_lib Threads::Threads)

# --- CLI ---
add_executable(tsstretch cli/tsstretch.cpp)
target_link_libraries(tsstretch PRIVATE ts_core)
