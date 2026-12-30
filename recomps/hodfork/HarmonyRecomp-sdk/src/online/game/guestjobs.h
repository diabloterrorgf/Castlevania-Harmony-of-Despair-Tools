// OpenHoD online: work a helper thread finishes for the game (a room search, a QoS lookup).
//
// The worker waits for other members first, up to a second, and only then writes into the game's memory. Meanwhile the
// game may cancel the request and free that memory (XMsgCancelIORequest), or the title ends and all of its memory goes
// (the player quits, or the SDK's "Restart" launches the title again in this process). So every write goes through Write,
// which does nothing once the job is dead, and Cancel and End return only when no write is running.
#pragma once

#include <cstdint>
#include <map>
#include <memory>
#include <mutex>
#include <utility>
#include <vector>

namespace online::game::guestjobs {

struct Job {
  std::mutex mu;
  bool dead = false;  // (under mu: cancelled, done, or the title ended)
};

// Jobs by the guest address that names them. Lock order: a job's mutex before the book's.
class Book {
 public:
  // nullptr: the title has ended, nothing may be started for it. A job still under way at the same address is of a
  // request the game has given up: it dies.
  std::shared_ptr<Job> Begin(uint32_t key) {
    auto job = std::make_shared<Job>();
    std::shared_ptr<Job> old;
    {
      std::lock_guard lock(mu_);
      if (ended_) return nullptr;
      auto& at = jobs_[key];
      old = std::exchange(at, job);
    }
    if (old) Kill(*old);
    return job;
  }

  // Runs write() unless the job is dead; `last`: the job is done with it. False: dead, write() did not run.
  template <typename F>
  bool Write(uint32_t key, const std::shared_ptr<Job>& job, bool last, F write) {
    std::lock_guard lock(job->mu);
    if (job->dead) return false;
    write();
    if (last) {
      job->dead = true;
      std::lock_guard book(mu_);
      if (auto it = jobs_.find(key); it != jobs_.end() && it->second == job) jobs_.erase(it);
    }
    return true;
  }

  // The game gives the request up: answer() runs in the worker's place. False: no such job, or it was done already.
  template <typename F>
  bool Cancel(uint32_t key, F answer) {
    std::shared_ptr<Job> job;
    {
      std::lock_guard lock(mu_);
      if (auto it = jobs_.find(key); it != jobs_.end()) job = it->second;
    }
    return job && Write(key, job, true, answer);
  }

  // The title ended: no job writes any more, and none begins before Open.
  void End() {
    std::map<uint32_t, std::shared_ptr<Job>> jobs;
    {
      std::lock_guard lock(mu_);
      ended_ = true;
      jobs.swap(jobs_);
    }
    for (auto& [key, job] : jobs) Kill(*job);
  }
  void Open() {
    std::lock_guard lock(mu_);
    ended_ = false;
  }

 private:
  static void Kill(Job& job) {
    std::lock_guard lock(job.mu);
    job.dead = true;
  }

  std::mutex mu_;
  bool ended_ = false;
  std::map<uint32_t, std::shared_ptr<Job>> jobs_;
};

}  // namespace online::game::guestjobs
