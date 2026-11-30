#include "protocol/endpoint.hpp"
#include "content/world_package.hpp"

#include <emscripten/emscripten.h>
#include <cmath>
#include <nlohmann/json.hpp>

namespace {

using namespace woc::protocol;

std::optional<Endpoint> endpoint;
std::string output;

void store(Deliveries deliveries) {
    auto batch = nlohmann::json::array();
    for (auto& delivery : deliveries) {
        batch.push_back({
            {"connection", delivery.connection}, {"message", std::move(delivery.message)},
        });
    }
    output = batch.dump();
}

}

extern "C" {

// The worker supplies validated package files as borrowed bytes. C++ verifies
// the semantic bytes again and constructs the endpoint only on success.
EMSCRIPTEN_KEEPALIVE int woc_init(const char* manifest, std::size_t manifest_length,
                                 const char* world, std::size_t world_length,
                                 const char* characters, std::size_t characters_length,
                                 const char* initial_state, std::size_t initial_state_length) {
    using namespace woc::content;
    if (endpoint) {
        output = "WORLD_ALREADY_INITIALIZED";
        return 1;
    }
    try {
        if (!manifest || !world || manifest_length > max_manifest_bytes || world_length > max_world_bytes) {
            output = "WORLD_PACKAGE_INIT_SIZE";
            return 1;
        }
        if (characters_length > max_world_bytes || initial_state_length > max_world_bytes
            || (characters_length && !characters) || (initial_state_length && !initial_state)) {
            output = "WORLD_PACKAGE_INIT_SIZE";
            return 1;
        }
        std::map<std::string, std::string, std::less<>> modules;
        if (characters_length) modules.emplace("characters", std::string(characters, characters_length));
        if (initial_state_length) modules.emplace("initial-state", std::string(initial_state, initial_state_length));
        auto loaded = load_world(parse_manifest({manifest, manifest_length}), {world, world_length}, std::nullopt, modules);
        endpoint.emplace(std::move(loaded.definition), loaded.revision,
            std::move(loaded.semantic_hash), std::move(loaded.gameplay_hash));
        output.clear();
        return 0;
    } catch (const std::exception& error) {
        output = error.what();
        return 1;
    }
}

EMSCRIPTEN_KEEPALIVE void woc_open(ConnectionId connection) {
    if (endpoint) endpoint->open(connection);
    store({});
}

EMSCRIPTEN_KEEPALIVE void woc_close(ConnectionId connection) {
    store(endpoint ? endpoint->close(connection) : Deliveries{});
}

// Input is borrowed during this call. Output is owned by the module until the
// next open, close, receive or tick. Both buffers use explicit byte lengths.
EMSCRIPTEN_KEEPALIVE void woc_receive(ConnectionId connection, const char* input, std::size_t length) {
    store(endpoint ? endpoint->receive(connection, {input, length}) : Deliveries{});
}

EMSCRIPTEN_KEEPALIVE void woc_tick() {
    store(endpoint ? endpoint->tick() : Deliveries{});
}

EMSCRIPTEN_KEEPALIVE void woc_elapse(double real_microseconds) {
    if (!endpoint || !std::isfinite(real_microseconds) || real_microseconds <= 0) {
        store({});
        return;
    }
    store(endpoint->elapse(static_cast<std::uint64_t>(real_microseconds)));
}

EMSCRIPTEN_KEEPALIVE const char* woc_output_data() {
    return output.data();
}

EMSCRIPTEN_KEEPALIVE std::size_t woc_output_size() {
    return output.size();
}

}
