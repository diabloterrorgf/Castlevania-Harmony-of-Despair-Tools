/* The parts of the PE file format (Microsoft's published "PE Format" specification) that a title's executable is read by, under the names
 * the specification and <winnt.h> give them. Written for OpenHoD in place of a copy of the Windows SDK's header; same licence as the SDK.
 * With <winnt.h> included before, its own definitions are used and only what it lacks is added. */
#pragma once

#include <cstddef>
#include <cstdint>

#ifndef IMAGE_NT_SIGNATURE

#define IMAGE_DOS_SIGNATURE 0x5A4D
#define IMAGE_NT_SIGNATURE 0x00004550
#define IMAGE_NT_OPTIONAL_HDR32_MAGIC 0x010B
#define IMAGE_FILE_32BIT_MACHINE 0x0100
#define IMAGE_SUBSYSTEM_XBOX 14
#define IMAGE_DIRECTORY_ENTRY_EXCEPTION 3
#define IMAGE_NUMBEROF_DIRECTORY_ENTRIES 16
#define IMAGE_SIZEOF_SHORT_NAME 8

/* (read at any address: a file's headers can lie at an odd one) */
#ifdef _MSC_VER
#pragma pack(push, 1)
#endif

struct IMAGE_DOS_HEADER {
  uint16_t e_magic, e_cblp, e_cp, e_crlc, e_cparhdr, e_minalloc, e_maxalloc, e_ss, e_sp, e_csum, e_ip, e_cs, e_lfarlc, e_ovno;
  uint16_t e_res[4];
  uint16_t e_oemid, e_oeminfo;
  uint16_t e_res2[10];
  int32_t e_lfanew;
};

struct IMAGE_FILE_HEADER {
  uint16_t Machine, NumberOfSections;
  uint32_t TimeDateStamp, PointerToSymbolTable, NumberOfSymbols;
  uint16_t SizeOfOptionalHeader, Characteristics;
};

struct IMAGE_DATA_DIRECTORY {
  uint32_t VirtualAddress, Size;
};

struct IMAGE_OPTIONAL_HEADER32 {
  uint16_t Magic;
  uint8_t MajorLinkerVersion, MinorLinkerVersion;
  uint32_t SizeOfCode, SizeOfInitializedData, SizeOfUninitializedData, AddressOfEntryPoint, BaseOfCode, BaseOfData, ImageBase, SectionAlignment,
      FileAlignment;
  uint16_t MajorOperatingSystemVersion, MinorOperatingSystemVersion, MajorImageVersion, MinorImageVersion, MajorSubsystemVersion,
      MinorSubsystemVersion;
  uint32_t Win32VersionValue, SizeOfImage, SizeOfHeaders, CheckSum;
  uint16_t Subsystem, DllCharacteristics;
  uint32_t SizeOfStackReserve, SizeOfStackCommit, SizeOfHeapReserve, SizeOfHeapCommit, LoaderFlags, NumberOfRvaAndSizes;
  IMAGE_DATA_DIRECTORY DataDirectory[IMAGE_NUMBEROF_DIRECTORY_ENTRIES];
};

struct IMAGE_NT_HEADERS32 {
  uint32_t Signature;
  IMAGE_FILE_HEADER FileHeader;
  IMAGE_OPTIONAL_HEADER32 OptionalHeader;
};

struct IMAGE_SECTION_HEADER {
  uint8_t Name[IMAGE_SIZEOF_SHORT_NAME];
  union {
    uint32_t PhysicalAddress, VirtualSize;
  } Misc;
  uint32_t VirtualAddress, SizeOfRawData, PointerToRawData, PointerToRelocations, PointerToLinenumbers;
  uint16_t NumberOfRelocations, NumberOfLinenumbers;
  uint32_t Characteristics;
};

#ifdef _MSC_VER
#pragma pack(pop)
#endif

#endif /* IMAGE_NT_SIGNATURE */

#ifndef IMAGE_SIZEOF_NT_OPTIONAL_HEADER
#define IMAGE_SIZEOF_NT_OPTIONAL_HEADER 224
#endif
#ifndef IMAGE_FILE_MACHINE_POWERPCBE
#define IMAGE_FILE_MACHINE_POWERPCBE 0x01F2 /* the Xbox 360's */
#endif

static_assert(sizeof(IMAGE_DOS_HEADER) == 64 && offsetof(IMAGE_DOS_HEADER, e_lfanew) == 60);
static_assert(sizeof(IMAGE_NT_HEADERS32) == 24 + IMAGE_SIZEOF_NT_OPTIONAL_HEADER && offsetof(IMAGE_NT_HEADERS32, OptionalHeader) == 24);
static_assert(offsetof(IMAGE_NT_HEADERS32, OptionalHeader.DataDirectory) == 120 && offsetof(IMAGE_NT_HEADERS32, OptionalHeader.Subsystem) == 92);
static_assert(sizeof(IMAGE_SECTION_HEADER) == 40 && offsetof(IMAGE_SECTION_HEADER, Characteristics) == 36);
