# Build de l'external Max tsstretch~ via le max-sdk (max-sdk-base).
# Le max-sdk nomme l'external d'après CE dossier (tsstretch~) -> tsstretch~.mxo / .mxe64.
#
# Prérequis : un clone de max-sdk-base. Indique son chemin avec -DMAX_SDK_BASE=...
#
#   cmake -B build -DMAX_SDK_BASE=/chemin/vers/max-sdk-base
#   cmake --build build --config Release
#
# Voir ../BUILD-MAX.md pour le détail (Mac universal, Windows).
cmake_minimum_required(VERSION 3.19)

if (NOT MAX_SDK_BASE)
    foreach(cand
        "${CMAKE_CURRENT_SOURCE_DIR}/../../../max-sdk-base"
        "${CMAKE_CURRENT_SOURCE_DIR}/../../../../max-sdk-base"
        "${CMAKE_CURRENT_SOURCE_DIR}/../../../../source/max-sdk-base")
        if (EXISTS "${cand}/script/max-pretarget.cmake")
            set(MAX_SDK_BASE "${cand}")
        endif()
    endforeach()
endif()

if (NOT MAX_SDK_BASE OR NOT EXISTS "${MAX_SDK_BASE}/script/max-pretarget.cmake")
    message(FATAL_ERROR
        "max-sdk-base introuvable. Clone-le puis relance avec "
        "-DMAX_SDK_BASE=/chemin/vers/max-sdk-base (voir ../BUILD-MAX.md).")
endif()

include(${MAX_SDK_BASE}/script/max-pretarget.cmake)

set(VENDOR_RB "${CMAKE_CURRENT_SOURCE_DIR}/../../vendor/rubberband")

include_directories(
    "${MAX_SDK_INCLUDES}"
    "${MAX_SDK_MSP_INCLUDES}"
    "${VENDOR_RB}"
)

add_library(${PROJECT_NAME} MODULE
    tsstretch~.cpp
    "${VENDOR_RB}/single/RubberBandSingle.cpp"
)

set_target_properties(${PROJECT_NAME} PROPERTIES CXX_STANDARD 17 CXX_STANDARD_REQUIRED ON)

find_package(Threads REQUIRED)
target_link_libraries(${PROJECT_NAME} PRIVATE Threads::Threads)

include(${MAX_SDK_BASE}/script/max-posttarget.cmake)
