/**
 * @file        base/progress_board.cpp
 * @brief       Progress lines of background work for the overlay (OpenHoD fork: shader pre-compile)
 */

#include <rex/progress_board.h>

#include <algorithm>
#include <cmath>
#include <format>

namespace rex {

ProgressBoard& ProgressBoard::Get() {
  static ProgressBoard board;
  return board;
}

ProgressBoard::Entry* ProgressBoard::Find(std::string_view id) {
  for (Entry& entry : entries_) {
    if (entry.line.id == id) {
      return &entry;
    }
  }
  return nullptr;
}

void ProgressBoard::Publish() {
  content_.store(!entries_.empty(), std::memory_order_relaxed);
}

void ProgressBoard::Set(std::string_view id, std::string text, f32 fraction) {
  std::lock_guard lock(mutex_);
  Entry* entry = Find(id);
  if (!entry) {
    entry = &entries_.emplace_back();
    entry->line.id = std::string(id);
  }
  entry->line.text = std::move(text);
  entry->line.fraction = fraction < 0.0f ? -1.0f : std::min(fraction, 1.0f);
  entry->finished = false;
  Publish();
}

void ProgressBoard::Finish(std::string_view id, std::string text, f64 seconds,
                           Clock::time_point now) {
  std::lock_guard lock(mutex_);
  Entry* entry = Find(id);
  if (!entry) {
    entry = &entries_.emplace_back();
    entry->line.id = std::string(id);
  }
  entry->line.text = std::move(text);
  entry->line.fraction = -1.0f;
  entry->finished = true;
  entry->until = now + std::chrono::duration_cast<Clock::duration>(
                           std::chrono::duration<f64>(std::max(seconds, 0.0)));
  Publish();
}

void ProgressBoard::Remove(std::string_view id) {
  std::lock_guard lock(mutex_);
  std::erase_if(entries_, [id](const Entry& entry) { return entry.line.id == id; });
  Publish();
}

void ProgressBoard::Clear() {
  std::lock_guard lock(mutex_);
  entries_.clear();
  Publish();
}

bool ProgressBoard::HasContent() const {
  return content_.load(std::memory_order_relaxed);
}

std::vector<ProgressLine> ProgressBoard::Snapshot(Clock::time_point now) {
  std::lock_guard lock(mutex_);
  std::erase_if(entries_, [now](const Entry& entry) { return entry.finished && entry.until <= now; });
  Publish();
  std::vector<ProgressLine> lines;
  lines.reserve(entries_.size());
  for (const Entry& entry : entries_) {
    lines.push_back(entry.line);
  }
  return lines;
}

void TimeLeftEstimator::Reset() {
  total_ = -1.0;
  oldest_ = 0;
  count_ = 0;
  next_sample_ = {};
  estimated_at_ = -1.0;
  has_end_ = false;
  text_.clear();
}

std::string TimeLeftEstimator::Update(f64 progress, f64 total, Clock::time_point now) {
  if (total != total_) {
    Reset();
    total_ = total;
  }
  if (total <= 0.0 || progress >= total) {
    text_.clear();
    return text_;
  }
  if (count_ != 0 && now < next_sample_) {
    return text_;
  }
  next_sample_ = now + std::chrono::seconds(1);
  const size_t slot = (oldest_ + count_) % kSamples;
  if (count_ == kSamples) {
    oldest_ = (oldest_ + 1) % kSamples;
  } else {
    ++count_;
  }
  time_[slot] = now;
  value_[slot] = progress;
  const auto window = std::chrono::duration_cast<Clock::duration>(std::chrono::duration<f64>(window_));
  while (count_ > 1 && now - time_[oldest_] > window) {
    oldest_ = (oldest_ + 1) % kSamples;
    --count_;
  }
  const f64 elapsed = std::chrono::duration<f64>(now - time_[oldest_]).count();
  const f64 gained = progress - value_[oldest_];
  // Moved forward past the last estimate: estimate the end again (Nioh: 6 samples over 5 s).
  if (progress > estimated_at_ && count_ >= 6 && elapsed >= 5.0 && gained > 0.0) {
    end_ = now + std::chrono::duration_cast<Clock::duration>(
                     std::chrono::duration<f64>((total - progress) * elapsed / gained));
    estimated_at_ = progress;
    has_end_ = true;
  }
  text_.clear();
  if (!has_end_) {
    return text_;
  }
  const f64 left = std::max(0.0, std::chrono::duration<f64>(end_ - now).count());
  const u64 seconds = static_cast<u64>(std::llround(left));
  text_ = std::format(" - about {:02}:{:02}:{:02} left", seconds / 3600, seconds / 60 % 60,
                      seconds % 60);
  return text_;
}

}  // namespace rex
