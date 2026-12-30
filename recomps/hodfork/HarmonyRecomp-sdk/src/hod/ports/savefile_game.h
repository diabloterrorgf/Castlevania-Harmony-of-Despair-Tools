// openhod: gives the save file its disk side and its notices (savefile.h Disk). Called at every start of the title.
#pragma once

#include <string>

namespace rex::filesystem {
class IFileSystem;
}

namespace hod::savefile {
void Arm(rex::filesystem::IFileSystem& file_system, void (*notice)(const std::string&));
}
