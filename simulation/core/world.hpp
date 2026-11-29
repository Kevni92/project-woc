#pragma once

#include "core/navigation.hpp"

#include <array>
#include <expected>
#include <map>
#include <string_view>

namespace woc {

enum class MovementStatus { idle, traveling, at_location };
enum class Activity { idle, traveling, working, sleeping };
enum class MoveRejection { location_not_found, already_traveling, already_at_location, unreachable };

struct Travel {
    Route route;
    std::optional<std::string_view> location;
    std::uint64_t started_at_ms;
    Distance traveled{};
    bool operator==(const Travel&) const = default;
};

struct Character {
    std::string_view id;
    std::string_view name;
    bool eligible;
    std::int64_t cash;
    GraphPosition position{};
    std::uint64_t position_revision{};
    std::optional<std::string_view> location;
    std::optional<Travel> travel;
    std::int64_t bank_balance{};
    Activity activity = Activity::idle;
    bool controlled = false;
    bool routine_dirty = true;

    [[nodiscard]] MovementStatus status() const;
};

struct MovementStarted {
    std::string_view character;
    NodeIndex destination;
    std::optional<std::string_view> location;
    std::uint64_t tick;
};

struct EntityArrived {
    std::string_view character;
    NodeIndex destination;
    std::optional<std::string_view> location;
    std::uint64_t tick;
};

struct MovementEvents {
    std::vector<MovementStarted> started;
    std::vector<EntityArrived> arrived;
};

inline constexpr std::size_t legacy_spawn_count = 3;

struct TimeWindow { unsigned start; unsigned end; };
struct JobDefinition { std::string work_location_id; TimeWindow hours; };
struct CharacterDefinition {
    std::string id;
    std::string name;
    bool resident;
    std::optional<std::string> home_location_id;
    std::optional<JobDefinition> job;
    std::optional<TimeWindow> sleep;
    std::array<unsigned, 4> attributes{};
    std::vector<std::string> relationship_ids;
    std::optional<std::array<NodeIndex, 2>> patrol;
};
struct CharacterInitialState {
    GraphPosition position;
    std::int64_t cash{};
    std::int64_t bank_balance{};
};

struct WorldDefinition {
    std::string id;
    unsigned version;
    Navigation navigation;
    NodeIndex start;
    std::map<std::string, NodeIndex, std::less<>> locations;
    std::array<GraphPosition, legacy_spawn_count> spawns;
    std::array<NodeIndex, 2> ambient_patrol;
    std::vector<CharacterDefinition> character_definitions;
    std::vector<CharacterInitialState> character_initial_states;
};

[[nodiscard]] std::uint64_t walking_duration_ms(Distance length);
[[nodiscard]] Distance walking_distance_mm(std::uint64_t elapsed_ms);

class World {
public:
    explicit World(WorldDefinition definition);
    World(const World&) = delete;
    World& operator=(const World&) = delete;

    [[nodiscard]] const auto& characters() const { return characters_; }
    [[nodiscard]] const WorldDefinition& definition() const { return definition_; }
    [[nodiscard]] std::uint64_t tick() const { return tick_; }
    [[nodiscard]] std::uint64_t simulation_time_ms() const { return tick_ * tick_duration_ms; }
    [[nodiscard]] std::uint64_t game_time_ms() const { return 8ULL * 60 * 60 * 1000 + simulation_time_ms(); }
    [[nodiscard]] std::uint64_t game_minutes() const { return game_time_ms() / 60'000; }
    [[nodiscard]] std::expected<Route, MoveRejection> preview(
        std::size_t character, std::string_view location) const;
    [[nodiscard]] std::expected<MovementStarted, MoveRejection> move_to(
        std::size_t character, std::string_view location);
    [[nodiscard]] MovementEvents advance();
    void set_controlled(std::size_t character, bool controlled);

    static constexpr std::uint64_t tick_duration_ms = 100;

private:
    MovementStarted start(Character& character, Route route, std::optional<std::string_view> location);

    const WorldDefinition definition_;
    std::uint64_t tick_ = 0;
    std::vector<Character> characters_;
    std::vector<std::size_t> routine_order_;
};

}
