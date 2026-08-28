#include <Eigen/Geometry>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <functional>
#include <iomanip>
#include <iterator>
#include <memory>
#include <mutex>
#include <optional>
#include <span>
#include <sstream>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include "geometry_msgs/msg/pose_stamped.hpp"
#include "openarm_vr/binary_protocol.hpp"
#include "openarm_vr/button_sequence_observer.hpp"
#include "openarm_vr/controller_frame_processor.hpp"
#include "openarm_vr/incremental_pose_mapper.hpp"
#include "openarm_vr/websocket_server.hpp"
#include "rclcpp/rclcpp.hpp"
#include "rm75_control_msgs/msg/joint_target.hpp"
#include "std_msgs/msg/bool.hpp"
#include "std_msgs/msg/float64.hpp"
#include "std_msgs/msg/string.hpp"
#include "std_msgs/msg/u_int8.hpp"
#include "std_msgs/msg/u_int8_multi_array.hpp"

namespace {

using Clock = std::chrono::steady_clock;
using DirectWebSocketInputServer = openarm_vr::DirectWebSocketInputServer;
using IncrementalPoseMapper = openarm_vr::IncrementalPoseMapper;

struct FrameMetadata {
  rclcpp::Time receive_stamp{0, 0, RCL_ROS_TIME};
  Clock::time_point receive_time{};
};

bool finite_pose(const geometry_msgs::msg::Pose& pose) {
  const double values[] = {
      pose.position.x,    pose.position.y,    pose.position.z,
      pose.orientation.x, pose.orientation.y, pose.orientation.z,
      pose.orientation.w,
  };
  return std::all_of(std::begin(values), std::end(values),
                     [](double value) { return std::isfinite(value); });
}

Eigen::Isometry3d to_isometry(const geometry_msgs::msg::Pose& pose) {
  Eigen::Quaterniond orientation(pose.orientation.w, pose.orientation.x,
                                 pose.orientation.y, pose.orientation.z);
  if (orientation.norm() < 1.0e-9) {
    throw std::invalid_argument("end-effector pose has a zero quaternion");
  }
  Eigen::Isometry3d transform = Eigen::Isometry3d::Identity();
  transform.translation() << pose.position.x, pose.position.y, pose.position.z;
  transform.linear() = orientation.normalized().toRotationMatrix();
  return transform;
}

IncrementalPoseMapper::Config mapper_config(rclcpp::Node* node) {
  IncrementalPoseMapper::Config config;
  config.translation_scale =
      node->get_parameter("translation_scale").as_double();
  config.rotation_scale = node->get_parameter("rotation_scale").as_double();
  const auto rpy = node->get_parameter("vr_to_world_rpy_deg").as_double_array();
  if (rpy.size() != 3u) {
    throw std::invalid_argument("vr_to_world_rpy_deg must contain 3 values");
  }
  config.vr_to_world_rpy_deg = {rpy[0], rpy[1], rpy[2]};
  config.gripper_closed_position =
      node->get_parameter("gripper_closed_position").as_double();
  config.gripper_open_position =
      node->get_parameter("gripper_open_position").as_double();
  config.gripper_open_snap_trigger =
      node->get_parameter("gripper_open_snap_trigger").as_double();
  config.gripper_close_snap_trigger =
      node->get_parameter("gripper_close_snap_trigger").as_double();
  config.gripper_command_min_interval_s =
      node->get_parameter("gripper_command_min_interval_s").as_double();
  config.gripper_command_immediate_delta =
      node->get_parameter("gripper_command_immediate_delta").as_double();
  config.position_smoothing_tau_s =
      node->get_parameter("position_smoothing_tau_s").as_double();
  config.rotation_smoothing_tau_s =
      node->get_parameter("rotation_smoothing_tau_s").as_double();
  config.position_step_limit_m =
      node->get_parameter("position_step_limit_m").as_double();
  config.rotation_step_limit_rad =
      node->get_parameter("rotation_step_limit_deg").as_double() *
      3.14159265358979323846 / 180.0;
  config.step_limit_min_gap_s =
      node->get_parameter("step_limit_min_gap_s").as_double();
  config.step_limit_recovery_s =
      node->get_parameter("step_limit_recovery_s").as_double();
  config.grip_release_debounce_s =
      node->get_parameter("grip_release_debounce_s").as_double();
  return config;
}

class IsaacVrControlNode : public rclcpp::Node {
 public:
  IsaacVrControlNode() : Node("isaac_vr_control_node") {
    declare_parameter<std::string>("controller_side", "right");
    declare_parameter<std::string>("base_frame", "base_footprint");
    declare_parameter<std::string>("controller_frame", "quest_tracking");
    declare_parameter<std::string>("ee_pose_topic", "/rm75/ee_pose");
    declare_parameter<std::string>("mapped_pose_topic",
                                   "/isaac_vr/right_mapper_pose");
    declare_parameter<std::string>("raw_pose_topic",
                                   "/isaac_vr/right_vr_pose");
    declare_parameter<std::string>("grip_active_topic",
                                   "/isaac_vr/right_grip_active");
    declare_parameter<std::string>("gripper_target_topic",
                                   "/rm75/gripper_target");
    declare_parameter<std::string>("gripper_position_topic",
                                   "/isaac_vr/right_gripper_position");
    declare_parameter<std::string>("input_state_topic",
                                   "/isaac_vr/input_state");
    declare_parameter<std::string>("raw_frame_topic",
                                   "/isaac_vr/debug/raw_frame");
    declare_parameter<std::string>("commit_success_topic",
                                   "/isaac_vr/collection/commit_success");
    declare_parameter<std::string>("abort_episode_topic",
                                   "/isaac_vr/collection/abort");
    declare_parameter<std::string>("gripper_joint_name", "gripper_joint");
    declare_parameter<double>("process_hz", 90.0);
    declare_parameter<double>("jitter_buffer_ms", 0.0);
    declare_parameter<int>("jitter_buffer_max_frames", 0);
    declare_parameter<double>("input_timeout_sec", 0.25);
    declare_parameter<double>("ee_pose_timeout_sec", 0.25);
    declare_parameter<std::vector<double>>("vr_to_world_rpy_deg",
                                           {90.0, 0.0, -90.0});
    declare_parameter<double>("translation_scale", 1.0);
    declare_parameter<double>("rotation_scale", 1.0);
    declare_parameter<double>("gripper_closed_position", 0.0);
    declare_parameter<double>("gripper_open_position", 0.85);
    declare_parameter<double>("gripper_open_snap_trigger", 0.05);
    declare_parameter<double>("gripper_close_snap_trigger", 0.50);
    declare_parameter<double>("gripper_command_min_interval_s", 0.10);
    declare_parameter<double>("gripper_command_immediate_delta", 0.25);
    declare_parameter<double>("position_smoothing_tau_s", 0.012);
    declare_parameter<double>("rotation_smoothing_tau_s", 0.018);
    declare_parameter<double>("position_step_limit_m", 0.025);
    declare_parameter<double>("rotation_step_limit_deg", 5.0);
    declare_parameter<double>("step_limit_min_gap_s", 0.06);
    declare_parameter<double>("step_limit_recovery_s", 0.06);
    declare_parameter<double>("grip_release_debounce_s", 0.20);
    declare_parameter<std::string>("direct_websocket_host", "0.0.0.0");
    declare_parameter<int>("direct_websocket_port", 8443);

    side_ = get_parameter("controller_side").as_string();
    base_frame_ = get_parameter("base_frame").as_string();
    controller_frame_ = get_parameter("controller_frame").as_string();
    input_timeout_sec_ = get_parameter("input_timeout_sec").as_double();
    ee_pose_timeout_sec_ = get_parameter("ee_pose_timeout_sec").as_double();
    gripper_joint_name_ = get_parameter("gripper_joint_name").as_string();
    const double process_hz = get_parameter("process_hz").as_double();
    const double jitter_ms = get_parameter("jitter_buffer_ms").as_double();
    const auto jitter_frames =
        get_parameter("jitter_buffer_max_frames").as_int();
    const auto websocket_port =
        get_parameter("direct_websocket_port").as_int();
    if (side_ != "left" && side_ != "right") {
      throw std::invalid_argument("controller_side must be left or right");
    }
    if (base_frame_.empty() || controller_frame_.empty()) {
      throw std::invalid_argument("base_frame and controller_frame are required");
    }
    if (process_hz <= 0.0 || input_timeout_sec_ <= 0.0 ||
        ee_pose_timeout_sec_ <= 0.0 || jitter_ms < 0.0 ||
        jitter_frames < 0 || websocket_port < 1 || websocket_port > 65535) {
      throw std::invalid_argument("invalid VR timing or WebSocket parameter");
    }

    mapper_ = std::make_unique<IncrementalPoseMapper>(mapper_config(this));
    processor_ = std::make_unique<openarm_vr::ControllerFrameProcessor>(
        openarm_vr::ControllerFrameProcessor::Config{
            .process_hz = process_hz,
            .jitter_buffer_ms = jitter_ms,
            .jitter_buffer_max_frames =
                static_cast<std::size_t>(jitter_frames),
        });

    ee_pose_sub_ = create_subscription<geometry_msgs::msg::PoseStamped>(
        get_parameter("ee_pose_topic").as_string(), rclcpp::QoS(10),
        std::bind(&IsaacVrControlNode::on_ee_pose, this,
                  std::placeholders::_1));
    mapped_pose_pub_ = create_publisher<geometry_msgs::msg::PoseStamped>(
        get_parameter("mapped_pose_topic").as_string(), rclcpp::QoS(10));
    raw_pose_pub_ = create_publisher<geometry_msgs::msg::PoseStamped>(
        get_parameter("raw_pose_topic").as_string(), rclcpp::QoS(10));
    grip_active_pub_ = create_publisher<std_msgs::msg::Bool>(
        get_parameter("grip_active_topic").as_string(), rclcpp::QoS(10));
    gripper_target_pub_ =
        create_publisher<rm75_control_msgs::msg::JointTarget>(
            get_parameter("gripper_target_topic").as_string(), rclcpp::QoS(10));
    gripper_position_pub_ = create_publisher<std_msgs::msg::Float64>(
        get_parameter("gripper_position_topic").as_string(), rclcpp::QoS(10));
    input_state_pub_ = create_publisher<std_msgs::msg::String>(
        get_parameter("input_state_topic").as_string(), rclcpp::QoS(1));
    raw_frame_pub_ = create_publisher<std_msgs::msg::UInt8MultiArray>(
        get_parameter("raw_frame_topic").as_string(), rclcpp::QoS(10));
    commit_success_pub_ = create_publisher<std_msgs::msg::UInt8>(
        get_parameter("commit_success_topic").as_string(), rclcpp::QoS(10).reliable());
    abort_episode_pub_ = create_publisher<std_msgs::msg::UInt8>(
        get_parameter("abort_episode_topic").as_string(), rclcpp::QoS(10).reliable());

    const auto period = std::chrono::duration_cast<std::chrono::nanoseconds>(
        std::chrono::duration<double>(1.0 / process_hz));
    process_timer_ = create_wall_timer(
        period, std::bind(&IsaacVrControlNode::process_latest, this));
    status_timer_ = create_wall_timer(
        std::chrono::milliseconds(500),
        std::bind(&IsaacVrControlNode::publish_input_state, this));

    websocket_server_ = std::make_unique<DirectWebSocketInputServer>(
        get_parameter("direct_websocket_host").as_string(),
        static_cast<std::uint16_t>(websocket_port),
        [this](std::vector<std::uint8_t> bytes) {
          on_websocket_frame(std::move(bytes));
        },
        [this](const std::string& message) {
          RCLCPP_INFO(get_logger(), "%s", message.c_str());
        },
        [this](std::uint64_t session_id) {
          pending_session_id_.store(session_id);
        });
    websocket_server_->start();
    RCLCPP_INFO(get_logger(),
                "isaac_vr ready: side=%s base=%s ws=%s:%ld process=%.1fHz",
                side_.c_str(), base_frame_.c_str(),
                get_parameter("direct_websocket_host").as_string().c_str(),
                websocket_port, process_hz);
  }

 private:
  void on_ee_pose(const geometry_msgs::msg::PoseStamped::SharedPtr message) {
    const std::string frame = message->header.frame_id.empty()
                                  ? base_frame_
                                  : message->header.frame_id;
    if (frame != base_frame_ || !finite_pose(message->pose)) {
      RCLCPP_WARN_THROTTLE(get_logger(), *get_clock(), 2000,
                           "rejecting ee pose: expected frame=%s got=%s",
                           base_frame_.c_str(), frame.c_str());
      return;
    }
    try {
      std::scoped_lock lock(anchor_mutex_);
      latest_robot_pose_ = to_isometry(message->pose);
      latest_robot_pose_time_ = Clock::now();
    } catch (const std::invalid_argument& error) {
      RCLCPP_WARN(get_logger(), "rejecting ee pose: %s", error.what());
    }
  }

  void on_websocket_frame(std::vector<std::uint8_t> bytes) {
    const auto frame = openarm_vr::decode_vrp1_frame(
        std::span<const std::uint8_t>(bytes.data(), bytes.size()));
    if (!frame.has_value()) {
      RCLCPP_WARN_THROTTLE(get_logger(), *get_clock(), 5000,
                           "ignoring invalid VRP1 frame");
      return;
    }
    std_msgs::msg::UInt8MultiArray raw_frame;
    raw_frame.data = bytes;
    raw_frame_pub_->publish(raw_frame);
    const auto receive_time = Clock::now();
    const auto receive_stamp = now();
    {
      std::scoped_lock lock(input_mutex_);
      if (metadata_.size() >= 512u) {
        metadata_.clear();
      }
      metadata_[frame->client_ts_ms] = FrameMetadata{
          .receive_stamp = receive_stamp,
          .receive_time = receive_time,
      };
      last_receive_time_ = receive_time;
      last_client_ts_ms_ = frame->client_ts_ms;
      ++frames_received_;
      input_timed_out_ = false;
    }
    processor_->push_frame(*frame, receive_time);
  }

  std::optional<Eigen::Isometry3d> current_robot_pose() {
    std::scoped_lock lock(anchor_mutex_);
    if (!latest_robot_pose_.has_value() ||
        !latest_robot_pose_time_.has_value()) {
      return std::nullopt;
    }
    const double age = std::chrono::duration<double>(
                           Clock::now() - *latest_robot_pose_time_)
                           .count();
    if (age > ee_pose_timeout_sec_) {
      return std::nullopt;
    }
    return latest_robot_pose_;
  }

  void maybe_reset_timeout() {
    bool reset = false;
    {
      std::scoped_lock lock(input_mutex_);
      if (!input_timed_out_ && last_receive_time_.has_value()) {
        const double age = std::chrono::duration<double>(
                               Clock::now() - *last_receive_time_)
                               .count();
        if (age > input_timeout_sec_) {
          input_timed_out_ = true;
          metadata_.clear();
          reset = true;
        }
      }
    }
    if (reset) {
      processor_->reset();
      mapper_->reset();
      button_observer_.reset();
      RCLCPP_WARN(get_logger(), "VR input timed out; mapper anchor cleared");
    }
  }

  FrameMetadata take_metadata(std::uint32_t client_ts_ms) {
    std::scoped_lock lock(input_mutex_);
    ++frames_processed_;
    const auto found = metadata_.find(client_ts_ms);
    if (found == metadata_.end()) {
      return FrameMetadata{.receive_stamp = now(),
                           .receive_time = Clock::now()};
    }
    const auto metadata = found->second;
    metadata_.erase(found);
    return metadata;
  }

  void process_latest() {
    const auto pending_session = pending_session_id_.exchange(0u);
    if (pending_session != 0u && pending_session != processed_session_id_) {
      processor_->reset();
      mapper_->reset();
      button_observer_.reset();
      {
        std::scoped_lock lock(input_mutex_);
        metadata_.clear();
        input_timed_out_ = false;
      }
      processed_session_id_ = pending_session;
      awaiting_grip_release_after_abort_ = true;
      RCLCPP_WARN(get_logger(),
                  "VR control moved to session=%lu; mapper cleared and Grip "
                  "release required",
                  static_cast<unsigned long>(pending_session));
      return;
    }
    maybe_reset_timeout();
    const auto frame = processor_->pop_ready_frame();
    if (!frame.has_value()) {
      return;
    }
    const auto metadata = take_metadata(frame->client_ts_ms);
    const auto& sample = side_ == "right" ? frame->right : frame->left;
    if (!sample.present) {
      mapper_->reset();
      button_observer_.reset();
      return;
    }

    const auto button_events = button_observer_.observe(sample);
    if (button_events.primary_pressed) {
      std_msgs::msg::UInt8 event;
      event.data = button_events.primary_sequence;
      commit_success_pub_->publish(event);
      {
        std::scoped_lock lock(input_mutex_);
        ++commit_success_events_;
      }
      RCLCPP_INFO(get_logger(),
                  "Quest A: commit-success request seq=%u",
                  static_cast<unsigned>(event.data));
    }
    if (button_events.secondary_pressed) {
      std_msgs::msg::UInt8 event;
      event.data = button_events.secondary_sequence;
      abort_episode_pub_->publish(event);
      {
        std::scoped_lock lock(input_mutex_);
        ++abort_episode_events_;
      }
      RCLCPP_INFO(get_logger(),
                  "Quest B: abort-and-reset request seq=%u",
                  static_cast<unsigned>(event.data));
      mapper_->reset();
      awaiting_grip_release_after_abort_ = true;
    }

    geometry_msgs::msg::PoseStamped raw;
    raw.header.stamp = metadata.receive_stamp;
    raw.header.frame_id = controller_frame_;
    raw.pose.position.x = sample.position.x;
    raw.pose.position.y = sample.position.y;
    raw.pose.position.z = sample.position.z;
    raw.pose.orientation.x = sample.orientation.x;
    raw.pose.orientation.y = sample.orientation.y;
    raw.pose.orientation.z = sample.orientation.z;
    raw.pose.orientation.w = sample.orientation.w;
    raw_pose_pub_->publish(raw);

    std_msgs::msg::Bool grip;
    grip.data = sample.grip_active;
    grip_active_pub_->publish(grip);

    // A reset must not reuse the Grip state that was active before Quest B.
    // Wait for an actual released frame before allowing a new mapper anchor.
    if (awaiting_grip_release_after_abort_) {
      if (sample.grip_active) {
        return;
      }
      awaiting_grip_release_after_abort_ = false;
      mapper_->reset();
      RCLCPP_INFO(get_logger(),
                  "Grip released after abort; next press may create a new anchor");
    }

    std::optional<Eigen::Isometry3d> anchor;
    if (mapper_->needs_robot_anchor(sample)) {
      anchor = current_robot_pose();
      if (!anchor.has_value()) {
        RCLCPP_WARN_THROTTLE(
            get_logger(), *get_clock(), 2000,
            "waiting for fresh %s in frame %s before VR anchor",
            get_parameter("ee_pose_topic").as_string().c_str(),
            base_frame_.c_str());
      }
    }
    const auto command = mapper_->update(sample, anchor);
    if (command.publish_pose) {
      geometry_msgs::msg::PoseStamped mapped;
      mapped.header.stamp = metadata.receive_stamp;
      mapped.header.frame_id = base_frame_;
      mapped.pose.position.x = command.position.x;
      mapped.pose.position.y = command.position.y;
      mapped.pose.position.z = command.position.z;
      mapped.pose.orientation.x = command.orientation.x;
      mapped.pose.orientation.y = command.orientation.y;
      mapped.pose.orientation.z = command.orientation.z;
      mapped.pose.orientation.w = command.orientation.w;
      mapped_pose_pub_->publish(mapped);
      std::scoped_lock lock(input_mutex_);
      last_pipeline_latency_ms_ =
          std::chrono::duration<double, std::milli>(Clock::now() -
                                                    metadata.receive_time)
              .count();
      max_pipeline_latency_ms_ =
          std::max(max_pipeline_latency_ms_, last_pipeline_latency_ms_);
    }
    if (command.publish_gripper) {
      rm75_control_msgs::msg::JointTarget target;
      target.header.stamp = metadata.receive_stamp;
      target.header.frame_id = base_frame_;
      target.joint_names = {gripper_joint_name_};
      target.position = {command.gripper_position};
      gripper_target_pub_->publish(target);
      std_msgs::msg::Float64 position;
      position.data = command.gripper_position;
      gripper_position_pub_->publish(position);
    }
  }

  void publish_input_state() {
    double input_age_ms = -1.0;
    std::uint64_t received = 0u;
    std::uint64_t processed = 0u;
    std::uint32_t client_ts = 0u;
    std::uint64_t commit_success_events = 0u;
    std::uint64_t abort_episode_events = 0u;
    double last_latency_ms = -1.0;
    double max_latency_ms = -1.0;
    {
      std::scoped_lock lock(input_mutex_);
      received = frames_received_;
      processed = frames_processed_;
      client_ts = last_client_ts_ms_;
      commit_success_events = commit_success_events_;
      abort_episode_events = abort_episode_events_;
      last_latency_ms = last_pipeline_latency_ms_;
      max_latency_ms = max_pipeline_latency_ms_;
      if (last_receive_time_.has_value()) {
        input_age_ms = std::chrono::duration<double, std::milli>(
                           Clock::now() - *last_receive_time_)
                           .count();
      }
    }
    const auto sessions =
        websocket_server_ ? websocket_server_->session_count() : 0u;
    const bool anchor_fresh = current_robot_pose().has_value();
    std::ostringstream stream;
    stream << std::fixed << std::setprecision(3)
           << "{\"websocket_sessions\":" << sessions
           << ",\"active_control_session\":"
           << (websocket_server_ ? websocket_server_->active_session_id() : 0u)
           << ",\"frames_received\":" << received
           << ",\"frames_processed\":" << processed
           << ",\"last_client_ts_ms\":" << client_ts
           << ",\"commit_success_events\":" << commit_success_events
           << ",\"abort_episode_events\":" << abort_episode_events
           << ",\"input_age_ms\":" << input_age_ms
           << ",\"last_pipeline_latency_ms\":" << last_latency_ms
           << ",\"max_pipeline_latency_ms\":" << max_latency_ms
           << ",\"ee_anchor_fresh\":"
           << (anchor_fresh ? "true" : "false")
           << ",\"awaiting_grip_release_after_abort\":"
           << (awaiting_grip_release_after_abort_ ? "true" : "false")
           << "}";
    std_msgs::msg::String message;
    message.data = stream.str();
    input_state_pub_->publish(message);
  }

  std::string side_;
  std::string base_frame_;
  std::string controller_frame_;
  std::string gripper_joint_name_;
  double input_timeout_sec_{0.25};
  double ee_pose_timeout_sec_{0.25};

  std::unique_ptr<openarm_vr::ControllerFrameProcessor> processor_;
  std::unique_ptr<IncrementalPoseMapper> mapper_;
  std::unique_ptr<DirectWebSocketInputServer> websocket_server_;
  openarm_vr::ButtonSequenceObserver button_observer_;

  std::mutex input_mutex_;
  std::unordered_map<std::uint32_t, FrameMetadata> metadata_;
  std::optional<Clock::time_point> last_receive_time_;
  std::uint64_t frames_received_{0u};
  std::uint64_t frames_processed_{0u};
  std::uint32_t last_client_ts_ms_{0u};
  std::uint64_t commit_success_events_{0u};
  std::uint64_t abort_episode_events_{0u};
  double last_pipeline_latency_ms_{-1.0};
  double max_pipeline_latency_ms_{-1.0};
  bool input_timed_out_{false};
  bool awaiting_grip_release_after_abort_{false};
  std::atomic<std::uint64_t> pending_session_id_{0u};
  std::uint64_t processed_session_id_{0u};

  std::mutex anchor_mutex_;
  std::optional<Eigen::Isometry3d> latest_robot_pose_;
  std::optional<Clock::time_point> latest_robot_pose_time_;

  rclcpp::Subscription<geometry_msgs::msg::PoseStamped>::SharedPtr ee_pose_sub_;
  rclcpp::Publisher<geometry_msgs::msg::PoseStamped>::SharedPtr mapped_pose_pub_;
  rclcpp::Publisher<geometry_msgs::msg::PoseStamped>::SharedPtr raw_pose_pub_;
  rclcpp::Publisher<std_msgs::msg::Bool>::SharedPtr grip_active_pub_;
  rclcpp::Publisher<rm75_control_msgs::msg::JointTarget>::SharedPtr
      gripper_target_pub_;
  rclcpp::Publisher<std_msgs::msg::Float64>::SharedPtr gripper_position_pub_;
  rclcpp::Publisher<std_msgs::msg::String>::SharedPtr input_state_pub_;
  rclcpp::Publisher<std_msgs::msg::UInt8MultiArray>::SharedPtr raw_frame_pub_;
  rclcpp::Publisher<std_msgs::msg::UInt8>::SharedPtr commit_success_pub_;
  rclcpp::Publisher<std_msgs::msg::UInt8>::SharedPtr abort_episode_pub_;
  rclcpp::TimerBase::SharedPtr process_timer_;
  rclcpp::TimerBase::SharedPtr status_timer_;
};

}  // namespace

int main(int argc, char* argv[]) {
  rclcpp::init(argc, argv);
  rclcpp::spin(std::make_shared<IsaacVrControlNode>());
  rclcpp::shutdown();
  return 0;
}
