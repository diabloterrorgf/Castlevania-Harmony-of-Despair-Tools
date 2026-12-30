// OpenHoD online: R1 step 6 on the game (pred.h, measure.h, hod/net/records_pred.h): the record stamp, remote-player
// prediction and the measurement log lines.
//
//   - "r1p" capability (side.h H5; startup.cpp lists it): while every member has it, each PC's player records carry
//     the prediction block (records_pred.h) and the copies of the others are predicted (pred.h).
//   - HOD_R1_PREDICT=0 (kits only): stamps and measurements stay, no copy is moved.
//   - Log lines (the game log, "[online] R1 measure: ..."): per member every kWindowSeconds of play and at the stage's
//     end (record rate, delay, jitter, gaps, apply delay); the audio underruns of the stage load and of play; at the
//     stage's end "R1 predict: ..." with what prediction did.
#pragma once

namespace rex::apu {
class IAudioSystem;
}

namespace online::game::pred {

// startup.cpp: arm with the hooks once online is up (title update 2 builds only), disarm at shutdown.
void Arm(bool title_update);
void Disarm();
// The app (harmonyrecomp_app.h OnInit): the audio system whose underrun counter the measurements read.
void SetAudio(rex::apu::IAudioSystem* audio);

}  // namespace online::game::pred
