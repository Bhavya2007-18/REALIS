cmake_minimum_required(VERSION 3.15)
project(REALIS VERSION 0.2.0 LANGUAGES CXX)

# C++17 standard
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)

# Compiler warnings
if(MSVC)
    add_compile_options(/W4)
else()
    add_compile_options(-Wall -Wextra -Wpedantic)
endif()

# Core engine library sources (C ABI compiled in dedicated targets to avoid duplicate symbols)
set(REALIS_SOURCES
    math/vec3.cpp
    math/quat.cpp
    math/mat3.cpp
    math/matrix_solver.cpp
    core/timestep.cpp
    core/integrator.cpp
    core/world.cpp
    core/simulation.cpp
    dynamics/rigid_body.cpp
    dynamics/force_registry.cpp
    dynamics/inertia.cpp
    dynamics/contact_resolver.cpp
    collision/broadphase.cpp
    collision/narrowphase.cpp
    collision/solver.cpp
    constraints/contact_constraint.cpp
    constraints/constraint_solver.cpp
    constraints/distance_constraint.cpp
    constraints/fixed_constraint.cpp
    constraints/hinge_constraint.cpp
    constraints/slider_constraint.cpp
    constraints/spring_constraint.cpp
    cad/cad_importer.cpp
    cad/cad_validator.cpp
    geometry/contact_generator.cpp
    geometry/topology_validator.cpp
    geometry/mesh_quality.cpp
    simulation/rigid_body_simulation.cpp
    coupling/rigid_fem_coupler.cpp
    energy/energy_monitor.cpp
    fluids/compressible_1d.cpp
)

include_directories(${CMAKE_CURRENT_SOURCE_DIR})

# Static core library
add_library(realis_core STATIC ${REALIS_SOURCES})

# Static C API library (for C++ unit/verification tests)
add_library(realis_c_api STATIC simulation/simulation_c_api.cpp)
target_link_libraries(realis_c_api PUBLIC realis_core)

# Native Shared Library C ABI (consumed by tools/cpp_bridge.py via ctypes; avoids pybind11 ABI issues)
if(NOT EMSCRIPTEN)
    add_library(realis_sim_shared SHARED simulation/simulation_c_api.cpp)
    target_compile_definitions(realis_sim_shared PRIVATE REALIS_BUILD_SHARED)
    target_link_libraries(realis_sim_shared PRIVATE realis_core)
    set_target_properties(realis_sim_shared PROPERTIES OUTPUT_NAME "realis_sim")
endif()

# Demo targets
add_executable(phase1_point_mass ../examples/phase1_point_mass.cpp)
target_link_libraries(phase1_point_mass PRIVATE realis_core)

add_executable(phase2_energy_drift ../examples/phase2_energy_drift.cpp)
target_link_libraries(phase2_energy_drift PRIVATE realis_core)

add_executable(phase3_rotation ../examples/phase3_rotation.cpp)
target_link_libraries(phase3_rotation PRIVATE realis_core)

add_executable(phase4_collision ../examples/phase4_collision.cpp)
target_link_libraries(phase4_collision PRIVATE realis_core)

add_executable(phase5_compressible ../examples/phase5_compressible.cpp)
target_link_libraries(phase5_compressible PRIVATE realis_core)

add_executable(phase6_multiphysics ../examples/phase6_multiphysics.cpp)
target_link_libraries(phase6_multiphysics PRIVATE realis_core)

add_executable(phase7_geometry ../examples/phase7_geometry.cpp)
target_link_libraries(phase7_geometry PRIVATE realis_core)

add_executable(phase8_verification ../examples/phase8_verification.cpp)
target_link_libraries(phase8_verification PRIVATE realis_core)

# CLI Simulator Bridge
add_executable(realis_simulator ../tools/realis_simulator.cpp)
target_link_libraries(realis_simulator PRIVATE realis_core)

# Testing & Verification Suite (CTest)
enable_testing()

add_executable(test_vec3 ../tests/unit/test_vec3.cpp)
target_link_libraries(test_vec3 PRIVATE realis_core)
add_test(NAME unit_vec3 COMMAND test_vec3)

add_executable(test_quat ../tests/unit/test_quat.cpp)
target_link_libraries(test_quat PRIVATE realis_core)
add_test(NAME unit_quat COMMAND test_quat)

add_executable(test_free_fall ../tests/physics/test_free_fall.cpp)
target_link_libraries(test_free_fall PRIVATE realis_core)
add_test(NAME physics_free_fall COMMAND test_free_fall)

add_executable(test_collision ../tests/physics/test_collision.cpp)
target_link_libraries(test_collision PRIVATE realis_core)
add_test(NAME physics_collision COMMAND test_collision)

add_executable(long_run_stability ../tests/regression/long_run_stability.cpp)
target_link_libraries(long_run_stability PRIVATE realis_core)
add_test(NAME regression_long_run_stability COMMAND long_run_stability)

add_executable(verify_resting_block ../tests/verification/verify_resting_block.cpp)
target_link_libraries(verify_resting_block PRIVATE realis_core)
add_test(NAME verify_resting_block COMMAND verify_resting_block)

add_executable(verify_sliding_block ../tests/verification/verify_sliding_block.cpp)
target_link_libraries(verify_sliding_block PRIVATE realis_core)
add_test(NAME verify_sliding_block COMMAND verify_sliding_block)

add_executable(verify_stacking ../tests/verification/verify_stacking.cpp)
target_link_libraries(verify_stacking PRIVATE realis_core)
add_test(NAME verify_stacking COMMAND verify_stacking)

add_executable(verify_bar1d ../tests/fem/verify_bar1d.cpp)
target_link_libraries(verify_bar1d PRIVATE realis_core)
add_test(NAME fem_verify_bar1d COMMAND verify_bar1d)

add_executable(test_c_api ../tests/verification/test_c_api.cpp)
target_link_libraries(test_c_api PRIVATE realis_c_api)
add_test(NAME verification_c_api COMMAND test_c_api)

add_executable(test_c_api_v2 ../tests/verification/test_c_api_v2.cpp)
target_link_libraries(test_c_api_v2 PRIVATE realis_c_api)
add_test(NAME verification_c_api_v2 COMMAND test_c_api_v2)

add_executable(test_conditioning_sweep ../tests/regression/test_conditioning_sweep.cpp)
target_link_libraries(test_conditioning_sweep PRIVATE realis_core)
add_test(NAME regression_conditioning_sweep COMMAND test_conditioning_sweep)

add_executable(verify_gear_train ../tests/verification/verify_gear_train.cpp)
target_link_libraries(verify_gear_train PRIVATE realis_core)
add_test(NAME verify_gear_train COMMAND verify_gear_train)

add_executable(verify_crank_slider ../tests/verification/verify_crank_slider.cpp)
target_link_libraries(verify_crank_slider PRIVATE realis_core)
add_test(NAME verify_crank_slider COMMAND verify_crank_slider)

add_executable(verify_pendulum ../tests/verification/verify_pendulum.cpp)
target_link_libraries(verify_pendulum PRIVATE realis_core)
add_test(NAME verify_pendulum COMMAND verify_pendulum)

add_executable(verify_double_pendulum ../tests/verification/verify_double_pendulum.cpp)
target_link_libraries(verify_double_pendulum PRIVATE realis_core)
add_test(NAME verify_double_pendulum COMMAND verify_double_pendulum)

add_executable(verify_angular_momentum ../tests/verification/verify_angular_momentum.cpp)
target_link_libraries(verify_angular_momentum PRIVATE realis_core)
add_test(NAME verify_angular_momentum COMMAND verify_angular_momentum)

add_executable(test_sat_angular_collision ../tests/physics/test_sat_angular_collision.cpp)
target_link_libraries(test_sat_angular_collision PRIVATE realis_core)
add_test(NAME physics_sat_angular_collision COMMAND test_sat_angular_collision)

# Emscripten/WASM Build Target
if(EMSCRIPTEN)
    add_executable(realis_sim_wasm simulation/simulation_c_api.cpp)
    target_link_libraries(realis_sim_wasm PRIVATE realis_core)
    set_target_properties(realis_sim_wasm PROPERTIES
        OUTPUT_NAME "realis_sim"
        SUFFIX ".js"
    )
    set(REALIS_WASM_EXPORTS "['_malloc','_free','_realis_sim_get_api_info','_realis_sim_get_api_info_out','_realis_sim_sizeof_constraint_def','_realis_sim_sizeof_body_state_d','_realis_sim_create','_realis_sim_destroy','_realis_sim_initialize','_realis_sim_step','_realis_sim_step_checked','_realis_sim_step_dt','_realis_sim_reset','_realis_sim_pause','_realis_sim_resume','_realis_sim_is_paused','_realis_sim_get_state','_realis_sim_free_state','_realis_sim_set_state','_realis_sim_add_body','_realis_sim_remove_body','_realis_sim_add_constraint','_realis_sim_remove_constraint','_realis_sim_clear','_realis_sim_get_frame','_realis_sim_get_frame_out','_realis_sim_free_frame','_realis_sim_free_frame_ptr','_realis_sim_get_body_state_d','_realis_sim_get_reactions','_realis_sim_free_reactions','_realis_sim_apply_force','_realis_sim_apply_torque','_realis_sim_set_velocity','_realis_sim_set_angular_velocity','_realis_sim_has_body','_realis_sim_compute_energy','_realis_sim_validate']")
    target_link_options(realis_sim_wasm PRIVATE
        -sEXPORTED_FUNCTIONS=${REALIS_WASM_EXPORTS}
        -sEXPORTED_RUNTIME_METHODS="['ccall','cwrap','HEAP32','HEAPU32','HEAPF32','HEAPF64','HEAPU8']"
        -sMODULARIZE=1
        -sEXPORT_ES6=1
        -sEXPORT_NAME="createRealisSim"
        -sENVIRONMENT="web,worker,node"
        -sALLOW_MEMORY_GROWTH=1
        -sINITIAL_MEMORY=64MB
        -sNO_EXIT_RUNTIME=1
    )
endif()

# Install rules
install(TARGETS realis_core realis_c_api DESTINATION lib)
if(NOT EMSCRIPTEN)
    install(TARGETS realis_sim_shared DESTINATION lib)
endif()
install(DIRECTORY
    math core dynamics collision constraints cad geometry simulation coupling fluids energy fem verification
    DESTINATION include/realis
    FILES_MATCHING PATTERN "*.hpp" PATTERN "*.h"
)

message(STATUS "REALIS Physics Engine Configuration Complete")
message(STATUS "  Version: ${PROJECT_VERSION}")
message(STATUS "  C++ Standard: ${CMAKE_CXX_STANDARD}")
