#include "application/simulation_host.hpp"

#include <algorithm>
#include <utility>

namespace woc {
namespace {

Rejection rejection(MoveRejection code) {
    switch (code) {
        case MoveRejection::location_not_found: return Rejection::location_not_found;
        case MoveRejection::already_traveling: return Rejection::already_traveling;
        case MoveRejection::already_at_location: return Rejection::already_at_location;
        case MoveRejection::unreachable: return Rejection::unreachable;
    }
    return Rejection::unreachable;
}

}

SessionId SimulationHost::connect() {
    const auto session = next_session_++;
    sessions_.emplace(session, std::nullopt);
    return session;
}

void SimulationHost::disconnect(SessionId session) {
    const auto entry = sessions_.find(session);
    if (entry == sessions_.end()) return;
    if (entry->second) {
        controllers_[*entry->second].reset();
        world_.set_controlled(*entry->second, false);
        ++revision_;
    }
    sessions_.erase(entry);
}

std::optional<std::size_t> SimulationHost::character_index(std::string_view id) const {
    const auto& characters = world_.characters();
    const auto found = std::ranges::find(characters, id, &Character::id);
    if (found == characters.end()) return std::nullopt;
    return static_cast<std::size_t>(found - characters.begin());
}

std::expected<std::optional<MovementStarted>, Rejection> SimulationHost::execute(
    SessionId session, CommandKind command, std::string_view character_id, std::string_view location) {
    const auto index = character_index(character_id);
    if (!index) return std::unexpected(Rejection::character_not_found);
    auto& controlled = sessions_.at(session);
    auto& controller = controllers_[*index];
    std::optional<MovementStarted> started;

    if (command == CommandKind::acquire) {
        if (!world_.characters()[*index].eligible) return std::unexpected(Rejection::not_eligible);
        if (controller == session) return started;
        if (controller) return std::unexpected(Rejection::character_busy);
        if (controlled) {
            controllers_[*controlled].reset();
            world_.set_controlled(*controlled, false);
        }
        controlled = index;
        controller = session;
        world_.set_controlled(*index, true);
    } else {
        if (controller != session) return std::unexpected(Rejection::not_controller);
        if (command == CommandKind::release) {
            controller.reset();
            controlled.reset();
            world_.set_controlled(*index, false);
        } else {
            auto movement = world_.move_to(*index, location);
            if (!movement) return std::unexpected(rejection(movement.error()));
            started = *movement;
        }
    }

    ++revision_;
    return started;
}

std::expected<RoutePreview, Rejection> SimulationHost::preview(
    SessionId session, std::string_view character_id, std::string_view location) const {
    const auto index = character_index(character_id);
    if (!index) return std::unexpected(Rejection::character_not_found);
    if (controllers_[*index] != session) return std::unexpected(Rejection::not_controller);
    auto route = world_.preview(*index, location);
    if (!route) return std::unexpected(rejection(route.error()));
    return RoutePreview{world_.characters()[*index].position_revision, std::move(*route)};
}

std::expected<void, Rejection> SimulationHost::set_time_factor(SessionId session, unsigned factor) {
    if (!sessions_.contains(session)) return std::unexpected(Rejection::not_controller);
    if (std::ranges::find(allowed_time_factors, factor) == allowed_time_factors.end()) {
        return std::unexpected(Rejection::invalid_time_factor);
    }
    if (time_factor_ != factor) {
        time_factor_ = factor;
        ++revision_;
    }
    return {};
}

View SimulationHost::view(SessionId session) const {
    View result{revision_, world_.tick(), world_.simulation_time_ms(), world_.game_time_ms(),
        world_.game_minutes(), time_factor_, {}, std::nullopt};
    const auto& characters = world_.characters();
    for (std::size_t i = 0; i < characters.size(); ++i) {
        const auto& character = characters[i];
        result.characters.push_back({
            character.id, character.name, character.eligible, controllers_[i].has_value(),
            definition().navigation.point(character.position), character.status(), character.travel, character.activity,
            character.eligible ? CharacterTier::resident : CharacterTier::ambient,
        });
    }
    if (const auto controlled = sessions_.at(session)) {
        const auto& character = characters[*controlled];
        const auto& details = definition().character_definitions[*controlled];
        ControlledCharacter projection{
            character.id, character.cash, character.position_revision, character.location, character.travel,
        };
        if (details.home_location_id) {
            projection.bank_balance = character.bank_balance;
            projection.home_location_id = *details.home_location_id;
            projection.job = details.job;
            projection.sleep = details.sleep;
            projection.attributes = details.attributes;
            for (const auto& id : details.relationship_ids) projection.relationship_ids.push_back(id);
        }
        result.controlled = std::move(projection);
    }
    return result;
}

MovementEvents SimulationHost::advance() {
    auto events = world_.advance();
    ++revision_;
    return events;
}

MovementEvents SimulationHost::advance_real_time(std::uint64_t elapsed_microseconds) {
    if (time_factor_ == 0 || elapsed_microseconds == 0) return {};
    accumulated_simulation_microseconds_ += elapsed_microseconds * time_factor_;
    constexpr auto quantum_microseconds = World::tick_duration_ms * 1000;
    MovementEvents events;
    while (accumulated_simulation_microseconds_ >= quantum_microseconds) {
        accumulated_simulation_microseconds_ -= quantum_microseconds;
        auto step = advance();
        events.started.insert(events.started.end(), step.started.begin(), step.started.end());
        events.arrived.insert(events.arrived.end(), step.arrived.begin(), step.arrived.end());
    }
    return events;
}

}
