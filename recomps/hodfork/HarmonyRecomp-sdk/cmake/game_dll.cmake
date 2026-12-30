# Windows: the translated game as a DLL of its own, openhod_game.dll, beside a program that holds none of it. A player's PC makes that DLL
# and the modules' from its own copy of the game; the program comes finished (HoD Tools' docs/research/WINDOWS_BUILD_ON_PC_PLAN.md). Our own
# builds are made the same way, so that what we test is what players get. scripts/game_dll.py says how the halves find each other.
include_guard(GLOBAL)

# After rexglue_setup_target(<program>), which puts the translated objects into the program: takes them out again.
function (openhod_game_dll program)
  find_package(Python3 REQUIRED COMPONENTS Interpreter)
  set(translated ${program}_recompiled)
  get_target_property(linked ${program} LINK_LIBRARIES)
  list(REMOVE_ITEM linked ${translated})
  set_target_properties(${program} PROPERTIES LINK_LIBRARIES "${linked}")
  # the list of the modules stays in the program: names and paths only
  set(registry "${CMAKE_CURRENT_SOURCE_DIR}/generated/default/module_registry.cpp")
  target_sources(${program} PRIVATE src/gamedll/program_side.cpp "${registry}")

  # the DLL's own GetRecompiledModule, which nobody calls, in a section of its own: the linker drops it with all it wants of the C++ library
  set_source_files_properties("${CMAKE_CURRENT_SOURCE_DIR}/generated/default/harmonyrecomp_init.cpp" TARGET_DIRECTORY ${translated}
                              PROPERTIES COMPILE_OPTIONS -ffunction-sections)

  set(dir "${CMAKE_CURRENT_BINARY_DIR}/game_dll")
  get_filename_component(tools "${CMAKE_LINKER}" DIRECTORY)
  set(script "${CMAKE_CURRENT_SOURCE_DIR}/scripts/game_dll.py")
  # (the precompiled header is among a target's objects too, and is none)
  set(theirs "$<FILTER:$<FILTER:$<TARGET_OBJECTS:${translated}>,EXCLUDE,module_registry>,INCLUDE,[.]obj$>")
  set(ours "$<FILTER:$<TARGET_OBJECTS:${program}_common>,INCLUDE,[.]obj$>")
  file(GENERATE OUTPUT "${dir}/ours.txt" CONTENT "$<JOIN:${ours},\n>\n")
  file(GENERATE OUTPUT "${dir}/theirs.txt" CONTENT "$<JOIN:${theirs},\n>\n")
  set(made "${dir}/program.lib" "${dir}/game.lib" "${dir}/game.def" "${dir}/exports.def" "${dir}/replaced.obj" "${dir}/runtime.lib" "${dir}/maths.lib"
      "${dir}/nobody.lib")
  add_custom_command(
    OUTPUT ${made}
    COMMAND Python3::Interpreter -I "${script}" names --out "${dir}" --program "$<TARGET_FILE_NAME:${program}>" --bin "${tools}" --ours "${dir}/ours.txt" --game "${dir}/theirs.txt"
    DEPENDS "${script}" "${dir}/ours.txt" "${dir}/theirs.txt" $<TARGET_OBJECTS:${program}_common> $<TARGET_OBJECTS:${translated}>
    COMMAND_EXPAND_LISTS VERBATIM
  )
  get_target_property(sdk_lib rex::ppc IMPORTED_IMPLIB_RELEASE)
  get_filename_component(sdk_lib "${sdk_lib}" DIRECTORY)
  set(dll "${CMAKE_CURRENT_BINARY_DIR}/openhod_game.dll")
  add_custom_command(
    OUTPUT "${dll}"
    COMMAND Python3::Interpreter -I "${script}" link --out "${dir}" --program "$<TARGET_FILE_NAME:${program}>" --bin "${tools}" --game "${dir}/theirs.txt" --sdk "${sdk_lib}" --dll "${dll}"
    DEPENDS "${script}" ${made} $<TARGET_OBJECTS:${translated}>
    COMMAND_EXPAND_LISTS VERBATIM
  )
  add_custom_target(openhod_game ALL DEPENDS "${dll}")
  add_dependencies(${program} openhod_game)
  target_link_libraries(${program} PRIVATE "${dir}/game.lib")
  target_link_options(${program} PRIVATE "LINKER:/def:${dir}/exports.def")
  set_property(TARGET ${program} APPEND PROPERTY LINK_DEPENDS "${dir}/exports.def" "${dir}/game.lib")
endfunction ()
