# A compiler puts the full path of a source file into __FILE__, so asserts and log lines would name the folders of the
# person who built it. These options leave the part inside the given folders: a message still names file and line.
#
#   map_source_paths(FOLDER...)   for every C and C++ file from here on, third-party parts included
#
# Debug information keeps the full paths on a PC, where a debugger looks for the sources by them. The NDK always writes
# debug information, so an Android build maps it too.
function (map_source_paths)
  set(_option "-fmacro-prefix-map")
  if (ANDROID)
    set(_option "-ffile-prefix-map")
  endif ()
  foreach (_folder IN LISTS ARGN)
    if (NOT _folder)
      continue()
    endif ()
    cmake_path(CONVERT "${_folder}" TO_CMAKE_PATH_LIST _folder NORMALIZE)
    string(REGEX REPLACE "/+$" "" _folder "${_folder}")
    add_compile_options("$<$<COMPILE_LANGUAGE:C,CXX,OBJC,OBJCXX>:${_option}=${_folder}/=>")
    if (ANDROID)   # (the build folder itself, without a slash at its end)
      add_compile_options("$<$<COMPILE_LANGUAGE:C,CXX,OBJC,OBJCXX>:${_option}=${_folder}=.>")
    endif ()
  endforeach ()
endfunction ()

# build_gns.py passes this file as CMAKE_PROJECT_INCLUDE: CMake reads it after each project() of the library it builds.
map_source_paths("${CMAKE_SOURCE_DIR}" "${CMAKE_BINARY_DIR}" ${HOD_MAP_FOLDERS})
