cmake_minimum_required(VERSION 3.10)

project(cpp_diag LANGUAGES CXX)

add_executable(cpp_diag main.cpp)

target_compile_features(cpp_diag PRIVATE cxx_std_17)
set_target_properties(cpp_diag PROPERTIES
    CXX_STANDARD 17
    CXX_STANDARD_REQUIRED YES
    CXX_EXTENSIONS NO
)
