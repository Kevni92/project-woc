#include "core/world.hpp"

#include <utility>

namespace woc {
namespace {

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
            events.arrived.push_back(event);
        }
    }
    return events;
}

}
