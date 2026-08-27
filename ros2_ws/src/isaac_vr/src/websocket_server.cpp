#include "openarm_vr/websocket_server.hpp"

#include <algorithm>
#include <cctype>
#include <sstream>
#include <stdexcept>

namespace openarm_vr {

DirectWebSocketSession::DirectWebSocketSession(
    tcp::socket&& socket, FrameCallback frame_callback,
    StatusCallback status_callback, std::function<void()> close_callback)
    : socket_(std::move(socket)),
      frame_callback_(std::move(frame_callback)),
      status_callback_(std::move(status_callback)),
      close_callback_(std::move(close_callback)) {}

void DirectWebSocketSession::run() { do_read(); }

void DirectWebSocketSession::do_read() {
  if (state_ == ReadState::kHandshake) {
    net::async_read_until(
        socket_, handshake_buffer_, "\r\n\r\n",
        [self = shared_from_this()](const boost::system::error_code& error,
                                    std::size_t bytes_transferred) {
          self->on_handshake_read(error, bytes_transferred);
        });
    return;
  }

  if (state_ == ReadState::kHeader) {
    net::async_read(socket_, net::buffer(header_),
                    net::transfer_exactly(header_.size()),
                    [self = shared_from_this()](
                        const boost::system::error_code& error, std::size_t) {
                      self->on_header_read(error);
                    });
    return;
  }

  if (state_ == ReadState::kExtendedLength) {
    net::async_read(socket_, net::buffer(extended_length_),
                    net::transfer_exactly(extended_length_bytes_),
                    [self = shared_from_this()](
                        const boost::system::error_code& error, std::size_t) {
                      self->on_extended_length_read(error);
                    });
    return;
  }

  if (state_ == ReadState::kMask) {
    net::async_read(socket_, net::buffer(mask_),
                    net::transfer_exactly(mask_.size()),
                    [self = shared_from_this()](
                        const boost::system::error_code& error, std::size_t) {
                      self->on_mask_read(error);
                    });
    return;
  }

  payload_.assign(payload_length_, 0u);
  net::async_read(socket_, net::buffer(payload_),
                  net::transfer_exactly(payload_.size()),
                  [self = shared_from_this()](
                      const boost::system::error_code& error, std::size_t) {
                    self->on_payload_read(error);
                  });
}

void DirectWebSocketSession::on_handshake_read(
    const boost::system::error_code& error, std::size_t bytes_transferred) {
  if (handle_disconnect(error, "direct websocket handshake read")) return;

  std::string request(
      net::buffers_begin(handshake_buffer_.data()),
      net::buffers_begin(handshake_buffer_.data()) + bytes_transferred);
  handshake_buffer_.consume(bytes_transferred);
  const auto key = extract_websocket_key(request);
  if (key.empty()) {
    report("direct websocket rejected request without Sec-WebSocket-Key");
    close_socket();
    return;
  }

  const std::string accept = make_websocket_accept(key);
  const std::string response =
      "HTTP/1.1 101 Switching Protocols\r\n"
      "Upgrade: websocket\r\n"
      "Connection: Upgrade\r\n"
      "Sec-WebSocket-Accept: " +
      accept + "\r\nServer: openarm_vr_direct_websocket\r\n\r\n";
  auto response_buffer = std::make_shared<std::string>(response);
  net::async_write(
      socket_, net::buffer(*response_buffer),
      [self = shared_from_this(), response_buffer](
          const boost::system::error_code& write_error, std::size_t) {
        if (self->handle_disconnect(write_error,
                                    "direct websocket handshake write"))
          return;
        self->state_ = ReadState::kHeader;
        self->do_read();
      });
}

void DirectWebSocketSession::on_header_read(
    const boost::system::error_code& error) {
  if (handle_disconnect(error, "direct websocket header read")) return;

  const bool fin = (header_[0] & 0x80u) != 0u;
  const std::uint8_t opcode = header_[0] & 0x0Fu;
  masked_ = (header_[1] & 0x80u) != 0u;
  payload_length_ = header_[1] & 0x7Fu;
  if (!fin) {
    report("direct websocket fragmented frames not supported");
    close_socket();
    return;
  }
  if (opcode == 0x8u) {
    close_socket();
    return;
  }
  if (opcode != 0x2u) {
    state_ = ReadState::kHeader;
    do_read();
    return;
  }
  if (!masked_) {
    report("direct websocket client frame not masked");
    close_socket();
    return;
  }

  if (payload_length_ == 126u) {
    extended_length_bytes_ = 2u;
    state_ = ReadState::kExtendedLength;
  } else if (payload_length_ == 127u) {
    extended_length_bytes_ = 8u;
    state_ = ReadState::kExtendedLength;
  } else {
    state_ = ReadState::kMask;
  }
  do_read();
}

void DirectWebSocketSession::on_extended_length_read(
    const boost::system::error_code& error) {
  if (handle_disconnect(error, "direct websocket extended length read")) return;
  payload_length_ = 0u;
  for (std::size_t i = 0; i < extended_length_bytes_; ++i)
    payload_length_ = (payload_length_ << 8u) | extended_length_[i];
  state_ = ReadState::kMask;
  do_read();
}

void DirectWebSocketSession::on_mask_read(
    const boost::system::error_code& error) {
  if (handle_disconnect(error, "direct websocket mask read")) return;
  if (payload_length_ > 1024u) {
    report("direct websocket payload too large: " +
           std::to_string(payload_length_));
    close_socket();
    return;
  }
  state_ = ReadState::kPayload;
  do_read();
}

void DirectWebSocketSession::on_payload_read(
    const boost::system::error_code& error) {
  if (handle_disconnect(error, "direct websocket payload read")) return;
  for (std::size_t i = 0; i < payload_.size(); ++i)
    payload_[i] ^= mask_[i % mask_.size()];
  if (payload_.size() == 84u) frame_callback_(payload_);
  state_ = ReadState::kHeader;
  do_read();
}

bool DirectWebSocketSession::handle_disconnect(
    const boost::system::error_code& error, const std::string& action) {
  if (!error) return false;
  if (error == net::error::eof || error == net::error::connection_reset ||
      error == net::error::operation_aborted) {
    close_socket();
    return true;
  }
  report(action + " failed: " + error.message());
  close_socket();
  return true;
}

std::string DirectWebSocketSession::extract_websocket_key(
    const std::string& request) {
  std::istringstream stream(request);
  std::string line;
  while (std::getline(stream, line)) {
    if (!line.empty() && line.back() == '\r') line.pop_back();
    const auto colon = line.find(':');
    if (colon == std::string::npos) continue;
    std::string name = line.substr(0, colon);
    std::transform(
        name.begin(), name.end(), name.begin(),
        [](unsigned char ch) { return static_cast<char>(std::tolower(ch)); });
    if (name != "sec-websocket-key") continue;
    std::string value = line.substr(colon + 1u);
    value.erase(value.begin(),
                std::find_if(value.begin(), value.end(), [](char ch) {
                  return !std::isspace(static_cast<unsigned char>(ch));
                }));
    value.erase(
        std::find_if(value.rbegin(), value.rend(),
                     [](char ch) {
                       return !std::isspace(static_cast<unsigned char>(ch));
                     })
            .base(),
        value.end());
    return value;
  }
  return {};
}

std::string DirectWebSocketSession::make_websocket_accept(
    const std::string& key) {
  const std::string magic = key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11";
  std::array<unsigned char, SHA_DIGEST_LENGTH> digest{};
  SHA1(reinterpret_cast<const unsigned char*>(magic.data()), magic.size(),
       digest.data());
  return base64_encode(digest.data(), digest.size());
}

std::string DirectWebSocketSession::base64_encode(const unsigned char* data,
                                                  std::size_t length) {
  static constexpr char alphabet[] =
      "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  std::string encoded;
  encoded.reserve(((length + 2u) / 3u) * 4u);
  for (std::size_t i = 0; i < length; i += 3u) {
    const std::uint32_t a = data[i];
    const std::uint32_t b = i + 1u < length ? data[i + 1u] : 0u;
    const std::uint32_t c = i + 2u < length ? data[i + 2u] : 0u;
    const std::uint32_t triple = (a << 16u) | (b << 8u) | c;
    encoded.push_back(alphabet[(triple >> 18u) & 0x3Fu]);
    encoded.push_back(alphabet[(triple >> 12u) & 0x3Fu]);
    encoded.push_back(i + 1u < length ? alphabet[(triple >> 6u) & 0x3Fu] : '=');
    encoded.push_back(i + 2u < length ? alphabet[triple & 0x3Fu] : '=');
  }
  return encoded;
}

void DirectWebSocketSession::close_socket() {
  if (!closed_) {
    closed_ = true;
    if (close_callback_) close_callback_();
  }
  boost::system::error_code error;
  socket_.shutdown(tcp::socket::shutdown_both, error);
  socket_.close(error);
}

void DirectWebSocketSession::report(const std::string& message) {
  if (status_callback_) status_callback_(message);
}

// --- DirectWebSocketInputServer ---

DirectWebSocketInputServer::DirectWebSocketInputServer(
    std::string host, std::uint16_t port, FrameCallback frame_callback,
    StatusCallback status_callback, SessionCallback session_callback)
    : ioc_(1),
      acceptor_(ioc_),
      host_(std::move(host)),
      port_(port),
      frame_callback_(std::move(frame_callback)),
      status_callback_(std::move(status_callback)),
      session_callback_(std::move(session_callback)) {}

DirectWebSocketInputServer::~DirectWebSocketInputServer() { stop(); }

void DirectWebSocketInputServer::start() {
  beast::error_code error;
  const auto address = net::ip::make_address(host_, error);
  if (error)
    throw std::runtime_error("Invalid host '" + host_ +
                             "': " + error.message());
  const tcp::endpoint endpoint(address, port_);
  acceptor_.open(endpoint.protocol(), error);
  throw_on_error(error, "open acceptor");
  acceptor_.set_option(net::socket_base::reuse_address(true), error);
  throw_on_error(error, "set reuse_address");
  acceptor_.bind(endpoint, error);
  throw_on_error(error, "bind endpoint");
  acceptor_.listen(net::socket_base::max_listen_connections, error);
  throw_on_error(error, "listen endpoint");
  running_.store(true);
  do_accept();
  thread_ = std::thread([this]() { ioc_.run(); });
}

void DirectWebSocketInputServer::stop() {
  if (!running_.exchange(false)) return;
  net::post(ioc_, [this]() {
    beast::error_code error;
    acceptor_.close(error);
  });
  ioc_.stop();
  if (thread_.joinable()) thread_.join();
}

std::uint32_t DirectWebSocketInputServer::session_count() const {
  const int count = session_count_.load();
  return count > 0 ? static_cast<std::uint32_t>(count) : 0u;
}

std::uint64_t DirectWebSocketInputServer::active_session_id() const {
  return active_session_id_.load();
}

void DirectWebSocketInputServer::do_accept() {
  acceptor_.async_accept(net::make_strand(ioc_), [this](beast::error_code error,
                                                        tcp::socket socket) {
    if (!running_.load()) return;
    if (!error) {
      if (session_count_.load() >= kMaxSessions) {
        report("connection rejected: session limit reached");
        beast::error_code close_error;
        socket.shutdown(tcp::socket::shutdown_both, close_error);
        socket.close(close_error);
      } else {
        const auto session_id = next_session_id_.fetch_add(1u) + 1u;
        const auto previous_session = active_session_id_.exchange(session_id);
        const int sessions = session_count_.fetch_add(1) + 1;
        report("direct websocket control session activated; id=" +
               std::to_string(session_id) + " previous=" +
               std::to_string(previous_session) + " sessions=" +
               std::to_string(sessions));
        if (session_callback_) session_callback_(session_id);
        auto session = std::make_shared<DirectWebSocketSession>(
            std::move(socket),
            [this, session_id](std::vector<std::uint8_t> bytes) {
              if (active_session_id_.load() == session_id)
                frame_callback_(std::move(bytes));
            },
            status_callback_, [this, session_id] {
              session_count_.fetch_sub(1);
              auto expected = session_id;
              active_session_id_.compare_exchange_strong(expected, 0u);
            });
        session->run();
      }
    } else if (acceptor_.is_open())
      report("accept failed: " + error.message());
    if (acceptor_.is_open()) do_accept();
  });
}

void DirectWebSocketInputServer::throw_on_error(
    const beast::error_code& error, const std::string& action) const {
  if (error) throw std::runtime_error(action + " failed: " + error.message());
}

void DirectWebSocketInputServer::report(const std::string& message) const {
  if (status_callback_) status_callback_(message);
}

}  // namespace openarm_vr
