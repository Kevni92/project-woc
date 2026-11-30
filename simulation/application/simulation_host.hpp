#pragma once

#include "core/world.hpp"

#include <utility>

namespace woc {

using SessionId = std::uint64_t;

enum class CommandKind { acquire, release, move_to };

enum class Rejection {
    character_not_found,
    not_eligible,
    character_busy,
    not_controller,
    location_not_found,
    already_traveling,
    already_at_location,
    unreachable,
    invalid_time_factor,
};

enum class CharacterTier { resident, ambient };

inline constexpr std::array<unsigned, 6> allowed_time_factors{0, 1, 2, 5, 10, 60};

struct CharacterSummary {
    std::string_view id;
    std::string_view name;
    bool eligible;
    bool occupied;
    Position position;
    MovementStatus status;
    std::optional<Travel> travel;
    Activity activity;
    CharacterTier tier;
    bool operator==(const CharacterSummary&) const = default;
};

struct ControlledCharacter {
    std::string_view id;
    std::int64_t cash;
    std::uint64_t position_revision;
    std::optional<std::string_view> location;
    std::optional<Travel> travel;
    std::optional<std::int64_t> bank_balance;
    std::optional<std::string_view> home_location_id;
    std::optional<JobDefinition> job;
    std::optional<TimeWindow> sleep;
    std::optional<std::array<unsigned, 4>> attributes;
    std::vector<std::string_view> relationship_ids;
};

struct RoutePreview {
    std::uint64_t position_revision;
    Route route;
};

struct View {
    std::uint64_t revision;
    std::uint64_t tick;
    std::uint64_t simulation_time_ms;
    std::uint64_t game_time_ms;
    std::uint64_t game_minutes;
    unsigned time_factor;
    std::vector<CharacterSummary> characters;
    std::optional<ControlledCharacter> controlled;
};

class SimulationHost {
public:
    explicit SimulationHost(WorldDefinition definition) : world_(std::move(definition)), controllers_(world_.characters().size()) {}

    [[nodiscard]] SessionId connect();
    void disconnect(SessionId session);
    [[nodiscard]] std::expected<std::optional<MovementStarted>, Rejection> execute(
        SessionId session, CommandKind command, std::string_view character_id, std::string_view location = {});
    [[nodiscard]] std::expected<RoutePreview, Rejection> preview(
        SessionId session, std::string_view character_id, std::string_view location) const;
    [[nodiscard]] std::expected<void, Rejection> set_time_factor(SessionId session, unsigned factor);
    [[nodiscard]] View view(SessionId session) const;
    [[nodiscard]] const WorldDefinition& definition() const { return world_.definition(); }
    [[nodiscard]] std::uint64_t world_tick() const { return world_.tick(); }
    [[nodiscard]] std::uint64_t revision() const { return revision_; }
    [[nodiscard]] MovementEvents advance();
    [[nodiscard]] MovementEvents advance_real_time(std::uint64_t elapsed_microseconds);
    [[nodiscard]] unsigned time_factor() const { return time_factor_; }

private:
    [[nodiscard]] std::optional<std::size_t> character_index(std::string_view id) const;

    World world_;
    std::uint64_t revision_ = 0;
    SessionId next_session_ = 1;
    std::map<SessionId, std::optional<std::size_t>> sessions_;
    std::vector<std::optional<SessionId>> controllers_;
    unsigned time_factor_ = 1;
    std::uint64_t accumulated_simulation_microseconds_ = 0;
};

}
