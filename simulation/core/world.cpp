#include "core/world.hpp"

#include <algorithm>
#include <numeric>
#include <utility>

namespace woc {
namespace {

bool contains(TimeWindow window, std::uint64_t time_ms) {
    const auto minute = (time_ms / 60'000) % 1440;
    return window.start < window.end ? minute >= window.start && minute < window.end
                                     : minute >= window.start || minute < window.end;
}
}

std::uint64_t walking_duration_ms(Distance length) {
    if (length <= 0) return 0;
    // 4 km/h is exactly 10/9 millimeters per millisecond; duration rounds up.
    return static_cast<std::uint64_t>(length - length / 10);
}

Distance walking_distance_mm(std::uint64_t elapsed_ms) {
    // Divide before multiplying so the result remains safe for long simulations.
    return static_cast<Distance>((elapsed_ms / 9) * 10 + (elapsed_ms % 9) * 10 / 9);
}

MovementStatus Character::status() const {
    if (travel) return MovementStatus::traveling;
    return location ? MovementStatus::at_location : MovementStatus::idle;
}

World::World(WorldDefinition definition) : definition_(std::move(definition)) {
    for (std::size_t i = 0; i < definition_.character_definitions.size(); ++i) {
        const auto& data = definition_.character_definitions[i];
        const auto& initial = definition_.character_initial_states[i];
        characters_.push_back({data.id, data.name, data.resident, initial.cash, initial.position});
        characters_.back().bank_balance = initial.bank_balance;
        for (const auto& [id, access] : definition_.locations) {
            if (characters_[i].position == GraphPosition{.node = access}) {
                characters_[i].location = id;
                break;
            }
        }
    }
    routine_order_.resize(characters_.size());
    std::iota(routine_order_.begin(), routine_order_.end(), 0);
    std::ranges::sort(routine_order_, {}, [this](auto i) { return characters_[i].id; });
}

void World::set_controlled(std::size_t index, bool controlled) {
    auto& character = characters_.at(index);
    character.controlled = controlled;
    character.routine_dirty = true;
    character.activity = character.travel ? Activity::traveling : Activity::idle;
}

std::expected<Route, MoveRejection> World::preview(std::size_t index, std::string_view location) const {
    const auto& character = characters_.at(index);
    if (character.travel) return std::unexpected(MoveRejection::already_traveling);
    const auto target = definition_.locations.find(location);
    if (target == definition_.locations.end()) return std::unexpected(MoveRejection::location_not_found);
    auto route = definition_.navigation.route(character.position, target->second);
    if (!route) return std::unexpected(MoveRejection::unreachable);
    return std::move(*route);
}

MovementStarted World::start(Character& character, Route route, std::optional<std::string_view> location) {
    const auto destination = route.destination;
    character.location.reset();
    character.travel.emplace(std::move(route), location, simulation_time_ms(), 0);
    character.activity = Activity::traveling;
    ++character.position_revision;
    return {character.id, destination, location, tick_};
}

std::expected<MovementStarted, MoveRejection> World::move_to(std::size_t index, std::string_view location) {
    auto route = preview(index, location);
    if (!route) return std::unexpected(route.error());
    if (!route->length) return std::unexpected(MoveRejection::already_at_location);
    return start(characters_.at(index), std::move(*route), definition_.locations.find(location)->first);
}

MovementEvents World::advance() {
    MovementEvents events;
    const auto previous_time = game_time_ms();
    for (std::size_t i = 0; i < characters_.size(); ++i) {
        auto& ambient = characters_[i];
        const auto& patrol = definition_.character_definitions[i].patrol;
        if (patrol && !ambient.travel) {
            const auto& [a, b] = *patrol;
            const auto next = ambient.position == GraphPosition{.node = a} ? b : a;
            if (auto route = definition_.navigation.route(ambient.position, next); route && route->length) {
                events.started.push_back(start(ambient, std::move(*route), std::nullopt));
            }
        }
    }

    ++tick_;
    for (auto& character : characters_) {
        if (!character.travel) continue;
        auto& trip = *character.travel;
        const auto elapsed = simulation_time_ms() - trip.started_at_ms;
        const bool arrived = elapsed >= walking_duration_ms(trip.route.length);
        trip.traveled = arrived ? trip.route.length
            : walking_distance_mm(elapsed);
        character.position = definition_.navigation.position_on(trip.route, trip.traveled);
        ++character.position_revision;
        if (arrived) {
            const EntityArrived event{character.id, trip.route.destination, trip.location, tick_};
            character.location = trip.location;
            character.travel.reset();
            character.activity = Activity::idle;
            character.routine_dirty = true;
            events.arrived.push_back(event);
        }
    }
    for (const auto i : routine_order_) {
        auto& character = characters_[i];
        const auto& definition = definition_.character_definitions[i];
        if (!definition.resident || !definition.home_location_id || character.controlled) continue;
        const bool working_hours = definition.job && contains(definition.job->hours, game_time_ms());
        const bool sleeping_hours = definition.sleep && contains(*definition.sleep, game_time_ms());
        const bool changed = (definition.job && contains(definition.job->hours, previous_time) != working_hours)
            || (definition.sleep && contains(*definition.sleep, previous_time) != sleeping_hours);
        if (!character.routine_dirty && !changed) continue;
        character.routine_dirty = false;
        if (character.travel) continue;
        const auto& target = working_hours ? definition.job->work_location_id : *definition.home_location_id;
        const auto access = definition_.locations.at(target);
        if (character.position == GraphPosition{.node = access}) {
            character.activity = working_hours ? Activity::working
                : sleeping_hours ? Activity::sleeping : Activity::idle;
        } else {
            character.activity = Activity::idle;
            if (auto movement = move_to(i, target)) events.started.push_back(*movement);
        }
    }
    return events;
}

}
