#pragma once

#include <openssl/sha.h>

#include <array>
#include <atomic>
#include <boost/asio.hpp>
#include <cstdint>
#include <functional>
#include <memory>
#include <string>
#include <thread>
#include <vector>

namespace openarm_vr {

namespace net = boost::asio;
namespace beast = boost::system;
using tcp = net::ip::tcp;

class DirectWebSocketSession
    : public std::enable_shared_from_this<DirectWebSocketSession> {
 public:
  using FrameCallback = std::function<void(std::vector<std::uint8_t>)>;
  using StatusCallback = std::function<void(const std::string&)>;

  DirectWebSocketSession(tcp::socket&& socket, FrameCallback frame_callback,
                         StatusCallback status_callback,
                         std::function<void()> close_callback);
  void run();

 private:
  enum class ReadState {
    kHandshake,
    kHeader,
    kExtendedLength,
    kMask,
    kPayload
  };
  void do_read();
  void on_handshake_read(const boost::system::error_code& error,
                         std::size_t bytes_transferred);
  void on_header_read(const boost::system::error_code& error);
  void on_extended_length_read(const boost::system::error_code& error);
  void on_mask_read(const boost::system::error_code& error);
  void on_payload_read(const boost::system::error_code& error);
  bool handle_disconnect(const boost::system::error_code& error,
                         const std::string& action);
  static std::string extract_websocket_key(const std::string& request);
  static std::string make_websocket_accept(const std::string& key);
  static std::string base64_encode(const unsigned char* data,
                                   std::size_t length);
  void close_socket();
  void report(const std::string& message);

  tcp::socket socket_;
  net::streambuf handshake_buffer_;
  ReadState state_{ReadState::kHandshake};
  std::array<std::uint8_t, 2> header_{};
  std::array<std::uint8_t, 8> extended_length_{};
  std::array<std::uint8_t, 4> mask_{};
  std::vector<std::uint8_t> payload_;
  std::uint64_t payload_length_{0u};
  std::size_t extended_length_bytes_{0u};
  bool masked_{false};
  bool closed_{false};
  FrameCallback frame_callback_;
  StatusCallback status_callback_;
  std::function<void()> close_callback_;
};

class DirectWebSocketInputServer {
 public:
  using FrameCallback = DirectWebSocketSession::FrameCallback;
  using StatusCallback = DirectWebSocketSession::StatusCallback;
  using SessionCallback = std::function<void(std::uint64_t)>;

  DirectWebSocketInputServer(std::string host, std::uint16_t port,
                             FrameCallback frame_callback,
                             StatusCallback status_callback,
                             SessionCallback session_callback = {});
  ~DirectWebSocketInputServer();
  void start();
  void stop();
  std::uint32_t session_count() const;
  std::uint64_t active_session_id() const;

 private:
  void do_accept();
  void throw_on_error(const beast::error_code& error,
                      const std::string& action) const;
  void report(const std::string& message) const;

  net::io_context ioc_;
  tcp::acceptor acceptor_;
  std::thread thread_;
  std::atomic<int> session_count_{0};
  std::atomic<std::uint64_t> next_session_id_{0u};
  std::atomic<std::uint64_t> active_session_id_{0u};
  static constexpr int kMaxSessions = 4;  // 只允许最新会话写控制帧
  std::atomic_bool running_{false};
  std::string host_;
  std::uint16_t port_{0u};
  FrameCallback frame_callback_;
  StatusCallback status_callback_;
  SessionCallback session_callback_;
};

}  // namespace openarm_vr
