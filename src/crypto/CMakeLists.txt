# Copyright (c) The Bitcoin Core developers
# Distributed under the MIT software license, see the accompanying
# file COPYING or https://opensource.org/license/mit.

add_library(bitcoin_crypto STATIC EXCLUDE_FROM_ALL
  $<$<NOT:$<STREQUAL:${CMAKE_SYSTEM_NAME},Generic>>:aes.cpp>
  chacha20.cpp
  chacha20poly1305.cpp
  hex_base.cpp
  hkdf_sha256_32.cpp
  hmac_sha256.cpp
  hmac_sha512.cpp
  muhash.cpp
  poly1305.cpp
  ripemd160.cpp
  sha1.cpp
  sha256.cpp
  sha256_sse4.cpp
  sha3.cpp
  sha512.cpp
  siphash.cpp
  ../support/cleanse.cpp
  $<$<NOT:$<STREQUAL:${CMAKE_SYSTEM_NAME},Generic>>:../support/lockedpool.cpp>
)

target_link_libraries(bitcoin_crypto
  PRIVATE
    core_interface
)

# Bitcoin Quantum: ML-DSA-44 (FIPS 204) from vendored mldsa-native, see mldsa/README.md.
add_library(btq_mldsa STATIC EXCLUDE_FROM_ALL mldsa/mldsa_native.c)
target_compile_definitions(btq_mldsa PRIVATE MLD_CONFIG_FILE="btq_mldsa_config.h")
target_include_directories(btq_mldsa PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/mldsa)
set_target_properties(btq_mldsa PROPERTIES C_STANDARD 99 C_VISIBILITY_PRESET hidden POSITION_INDEPENDENT_CODE ON)
target_sources(bitcoin_crypto PRIVATE mldsa44.cpp)
set_source_files_properties(mldsa44.cpp PROPERTIES INCLUDE_DIRECTORIES ${CMAKE_CURRENT_SOURCE_DIR}/mldsa)
target_link_libraries(bitcoin_crypto PRIVATE btq_mldsa)

if(HAVE_SSE41)
  target_compile_definitions(bitcoin_crypto PRIVATE ENABLE_SSE41)
  target_sources(bitcoin_crypto PRIVATE sha256_sse41.cpp)
  set_property(SOURCE sha256_sse41.cpp PROPERTY
    COMPILE_OPTIONS ${SSE41_CXXFLAGS}
  )
endif()

if(HAVE_AVX2)
  target_compile_definitions(bitcoin_crypto PRIVATE ENABLE_AVX2)
  target_sources(bitcoin_crypto PRIVATE sha256_avx2.cpp)
  set_property(SOURCE sha256_avx2.cpp PROPERTY
    COMPILE_OPTIONS ${AVX2_CXXFLAGS}
  )
endif()

if(HAVE_SSE41 AND HAVE_X86_SHANI)
  target_compile_definitions(bitcoin_crypto PRIVATE ENABLE_SSE41 ENABLE_X86_SHANI)
  target_sources(bitcoin_crypto PRIVATE sha256_x86_shani.cpp)
  set_property(SOURCE sha256_x86_shani.cpp PROPERTY
    COMPILE_OPTIONS ${SSE41_CXXFLAGS} ${X86_SHANI_CXXFLAGS}
  )
endif()

if(HAVE_ARM_SHANI)
  target_compile_definitions(bitcoin_crypto PRIVATE ENABLE_ARM_SHANI)
  target_sources(bitcoin_crypto PRIVATE sha256_arm_shani.cpp)
  set_property(SOURCE sha256_arm_shani.cpp PROPERTY
    COMPILE_OPTIONS ${ARM_SHANI_CXXFLAGS}
  )
endif()

# Bitcoin Qnics proof of work: RandomX v1.2.3 (tevador/RandomX, BSD-3-Clause,
# vendored unchanged in randomx/, see randomx/VENDORED.md). Built with its own
# flags only, so -maes etc. never reach the rest of the code.
set(btq_randomx_sources
  aes_hash.cpp argon2_ref.c argon2_ssse3.c argon2_avx2.c bytecode_machine.cpp cpu.cpp
  dataset.cpp soft_aes.cpp virtual_memory.c vm_interpreted.cpp allocator.cpp
  assembly_generator_x86.cpp instruction.cpp randomx.cpp superscalar.cpp vm_compiled.cpp
  vm_interpreted_light.cpp argon2_core.c blake2_generator.cpp instructions_portable.cpp
  reciprocal.c virtual_machine.cpp vm_compiled_light.cpp blake2/blake2b.c)
list(TRANSFORM btq_randomx_sources PREPEND randomx/src/)
string(TOLOWER "${CMAKE_SYSTEM_PROCESSOR}" btq_rx_arch)
set(btq_rx_x86 OFF)
if(CMAKE_SIZEOF_VOID_P EQUAL 8 AND btq_rx_arch MATCHES "^(x86_64|amd64|x86-64)$")
  set(btq_rx_x86 ON)
  list(APPEND btq_randomx_sources randomx/src/jit_compiler_x86.cpp randomx/src/jit_compiler_x86_static.S)
  enable_language(ASM)
  set_property(SOURCE randomx/src/jit_compiler_x86_static.S PROPERTY LANGUAGE ASM)
  if(NOT WIN32)
    # No executable stack for the whole program because of one assembly file.
    set_source_files_properties(randomx/src/jit_compiler_x86_static.S PROPERTIES COMPILE_OPTIONS "-Wa,--noexecstack")
  endif()
  set_source_files_properties(randomx/src/argon2_ssse3.c PROPERTIES COMPILE_OPTIONS -mssse3)
  set_source_files_properties(randomx/src/argon2_avx2.c PROPERTIES COMPILE_OPTIONS -mavx2)
endif()
add_library(btq_randomx STATIC EXCLUDE_FROM_ALL ${btq_randomx_sources})
target_include_directories(btq_randomx PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/randomx/src)
set_target_properties(btq_randomx PROPERTIES CXX_STANDARD 17 POSITION_INDEPENDENT_CODE ON)
if(btq_rx_x86)
  target_compile_options(btq_randomx PRIVATE -maes)
endif()
find_package(Threads REQUIRED)
target_link_libraries(btq_randomx PRIVATE Threads::Threads)
