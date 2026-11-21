cmake_minimum_required(VERSION 3.19)

include(${MAX_SDK_BASE_DIR}/script/max-pretarget.cmake)

include_directories(
	"${C74_INCLUDES}"
	"${CMAKE_CURRENT_SOURCE_DIR}/../../core"
)

file(GLOB PROJECT_SRC "*.h" "*.c")
add_library(
	${PROJECT_NAME}
	MODULE
	${PROJECT_SRC}
	"${CMAKE_CURRENT_SOURCE_DIR}/../../core/mp3c.c"
	"${CMAKE_CURRENT_SOURCE_DIR}/../../core/mp3c.h"
)

include(${MAX_SDK_BASE_DIR}/script/max-posttarget.cmake)
