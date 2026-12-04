cmake_minimum_required(VERSION 3.16)
project(goose_and_pmu_ied LANGUAGES CXX)

# Real-time Bay Protection IED firmware (IEC 61850-8-1 GOOSE + IEEE C37.118 PMU)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
endif()

add_compile_options(-Wall -Wextra -Wpedantic)

add_executable(ied_demo
    goose_and_pmu_ied.cpp
    goose_and_pmu_ied.hpp
)

# Linux deployment: link pthread + rt for the cyclic real-time task
find_package(Threads REQUIRED)
target_link_libraries(ied_demo PRIVATE Threads::Threads)

enable_testing()
add_test(NAME goose_class_p1_and_pmu COMMAND ied_demo)
