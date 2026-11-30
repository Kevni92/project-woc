#include "content/city.hpp"
#include "hosts/native/package_io.hpp"
#include "protocol/endpoint.hpp"

#include <algorithm>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <nlohmann/json.hpp>
#include <stdexcept>

namespace {

using namespace woc;
using nlohmann::json;

void check(bool condition, std::string_view message) {
    if (!condition) {
        std::cerr << message << '\n';
        std::exit(1);
    }
}

Navigation test_graph() {
    return {
        {{"start", {0, 0}}, {"beta", {0, 30000}}, {"alpha", {30000, 0}},
         {"destination", {30000, 30000}}, {"isolated", {100000, 100000}}},
        {{"start-beta", 0, 1, 30000, {{0, 0}, {0, 30000}}},
         {"beta-end", 1, 3, 30000, {{0, 30000}, {30000, 30000}}},
         {"start-alpha", 0, 2, 30000, {{0, 0}, {30000, 0}}},
         {"alpha-end", 2, 3, 30000, {{30000, 0}, {30000, 30000}}},
         {"detour", 0, 3, 86056, {{0, 0}, {50000, 0}, {30000, 30000}}}},
    };
}

void test_routing() {
    const auto graph = test_graph();
    const auto shortest = graph.route({.node = 0}, 3).value();
    check(shortest.length == 60000 && shortest.legs.size() == 2, "shortest path wins");
    check(graph.edges()[shortest.legs.front().edge].id == "start-alpha",
        "equal paths use stable node ID rather than input order");
    check(graph.geometry(shortest) == std::vector<Position>{{0, 0}, {30000, 0}, {30000, 30000}},
        "geometry follows the selected corner");
    check(graph.position_on(shortest, 30000) == GraphPosition{.node = 2}, "exact junction position");
    check(graph.point(graph.position_on(shortest, 45000)) == Position{30000, 15000},
        "partial progress on second edge");
    const auto reverse = graph.route({.edge = 2, .offset = 13000}, 0).value();
    check(reverse.length == 13000 && graph.geometry(reverse) == std::vector<Position>{{13000, 0}, {0, 0}}
        && graph.point(graph.position_on(reverse, 3000)) == Position{10000, 0}, "partial edge in reverse");
    const auto forward = graph.route({.edge = 2, .offset = 13000}, 3).value();
    check(forward.length == 47000 && graph.geometry(forward).front() == Position{13000, 0},
        "partial edge forward without moving to a node");
    const auto stationary = graph.route({.node = 0}, 0).value();
    check(stationary.length == 0 && stationary.legs.empty() && graph.geometry(stationary).size() == 1,
        "start equals destination");
    check(!graph.route({.node = 0}, 4) && !graph.route({.node = 0}, 5)
        && !graph.route({.edge = 2, .offset = 31000}, 3), "reject disconnected or invalid positions");

    WorldDefinition disconnected{"test", 2, test_graph(), 0, {{"isolated", 4}},
                                       {{{.node = 0}, {.node = 1}, {.node = 2}}}, {2, 3}};
    disconnected.character_definitions = {{.id = "resident-ada", .name = "Ada", .resident = true}};
    disconnected.character_initial_states = {{{.node = 0}, 100, 0}};
    World world(disconnected);
    check(world.move_to(0, "isolated").error() == MoveRejection::unreachable, "unreachable destination");
}

void test_content() {
    const auto& city = native::read_package(native::default_package).definition;
    const auto& graph = city.navigation;
    check(city.version == 2 && city.locations.size() == 6 && graph.nodes()[city.start].point == Position{0, 0},
        "Breakwater package with six access points");
    for (const auto& [id, access] : city.locations) {
        const auto route = graph.route({.node = city.start}, access).value();
        const auto points = graph.geometry(route);
        check(route.length > 0 && points.front() == Position{0, 0} && points.back() == graph.nodes()[access].point,
            "all access points have a nonempty route");
    }
    const auto node = [&](std::string_view id) {
        return static_cast<NodeIndex>(std::ranges::find(graph.nodes(), id, &Node::id) - graph.nodes().begin());
    };
    const auto connects = [&](std::string_view from, std::string_view to, std::string_view junction) {
        const auto geometry = graph.geometry(graph.route({.node = node(from)}, node(to)).value());
        return std::ranges::find(geometry, graph.nodes().at(node(junction)).point) != geometry.end();
    };
    check(connects("j-n267-n490", "access-overlook", "j-n257-n421"), "ridge crosses West Avenue");
    check(connects("j-n451-n221", "j-n257-n421", "j-n245-n222"), "offset north junction is explicit");
    check(connects("j-353-n104", "j-n12-4", "j-n12-n103"), "shore connects to Central Street");
    check(connects("j-372-23", "j-n245-104", "j-292-23"), "library joins Civic Avenue");
    check(graph.point(city.spawns[1]) == Position{10000, 4000}, "Ben starts inside a civic edge");

    std::ifstream file("content/public/worlds/breakwater/world.json");
    const auto original = json::parse(file);
    const auto reject = [&](const auto& edit, std::string_view error) {
        auto altered = original;
        edit(altered);
        try {
            static_cast<void>(content::load_city(altered.dump()));
        } catch (const std::invalid_argument& reason) {
            check(std::string_view(reason.what()).find(error) != std::string_view::npos, error);
            return;
        }
        check(false, error);
    };
    reject([](auto& data) { data["navigation"]["edges"][0]["lengthMm"] = 0; }, "/lengthMm");
    reject([](auto& data) { data["navigation"]["edges"][0]["lengthMm"] = 1; }, "Incorrect navigation length");
    reject([](auto& data) { data["navigation"]["edges"][0]["path"][0] = {0, 0}; }, "Invalid navigation edge");
    reject([](auto& data) { data["navigation"]["edges"][0]["mode"] = "car"; }, "/mode");
    reject([](auto& data) { data["navigation"]["nodes"].push_back(data["navigation"]["nodes"][0]); }, "duplicate node");
    reject([](auto& data) { data["navigation"]["edges"].push_back(data["navigation"]["edges"][0]); }, "duplicate edge");
    reject([](auto& data) { data["navigation"]["edges"].erase(0); }, "disconnected node");
    reject([](auto& data) { data["locations"][0]["access"] = "missing"; }, "unknown node");
    reject([](auto& data) { data["start"] = {1, 0}; }, "start position mismatch");
    reject([](auto& data) { data["navigation"]["spawns"]["resident-ben"]["offsetMm"] = 14000; }, "invalid spawn");
    reject([](auto& data) { data["land"][0] = {{-1, -1}, {1, -1}, {1, 1}, {-1, 1}}; }, "blocked edge");
    reject([](auto& data) {
        data["buildings"][0]["footprint"] = {{-1, 1}, {1, 1}, {1, 2}, {-1, 2}};
    }, "blocked edge");
}

void test_movement() {
    World world(native::read_package(native::default_package).definition);
    world.set_controlled(0, true);
    check(walking_duration_ms(0) == 0 && walking_duration_ms(66666) == 60000
        && walking_duration_ms(66667) == 60001 && walking_duration_ms(200000) == 180000
        && walking_duration_ms(200001) == 180001, "ETA rounds once in simulated milliseconds");
    for (int i = 0; i < 574800; ++i) static_cast<void>(world.advance());
    check(world.game_minutes() == 1438, "depart just before midnight");
    check(world.preview(0, "missing").error() == MoveRejection::location_not_found, "unknown place");
    const auto preview = world.preview(0, "workshop").value();
    check(preview.length == 243629 && world.characters()[0].status() == MovementStatus::idle,
        "preview is read only");
    const auto departure = world.move_to(0, "workshop").value();
    check(departure.character == "resident-ada" && departure.location == "workshop"
        && departure.tick == 574800 && world.characters()[0].travel->route == preview, "start event follows state");
    check(world.move_to(0, "cafe").error() == MoveRejection::already_traveling, "no rerouting in MVP");
    const auto& ada = world.characters()[0];
    const auto& graph = world.definition().navigation;
    for (const auto distance : {66666, 133333, 200000}) {
        MovementEvents events;
        for (int i = 0; i < 600; ++i) {
            auto step = world.advance();
            events.arrived.insert(events.arrived.end(), step.arrived.begin(), step.arrived.end());
        }
        check(std::ranges::none_of(events.arrived, [](const auto& event) { return event.character == "resident-ada"; }),
            "no premature arrival");
        check(ada.travel->traveled == distance && ada.position == graph.position_on(preview, distance), "60-second progress");
        if (distance == 66666) {
            check(graph.point(ada.position) == Position{-12000, 54666}, "multiple edges within first tick");
        }
    }
    MovementEvents arrivalSteps;
    for (int i = 0; i < 393; ++i) {
        auto step = world.advance();
        arrivalSteps.arrived.insert(arrivalSteps.arrived.end(), step.arrived.begin(), step.arrived.end());
    }
    const auto& arrived = arrivalSteps.arrived;
    const auto ada_arrival = std::ranges::find(arrived, std::string_view("resident-ada"), &EntityArrived::character);
    check(std::ranges::count(arrived, std::string_view("resident-ada"), &EntityArrived::character) == 1
        && ada_arrival != arrived.end() && ada_arrival->location == "workshop" && ada_arrival->tick == 576993,
        "single arrival event");
    check(world.game_minutes() == 1441 && ada.status() == MovementStatus::at_location && !ada.travel
        && ada.location == "workshop" && graph.point(ada.position) == Position{26000, 225000},
        "arrival at the exact access point after midnight");
    check(world.preview(0, "workshop")->length == 0
        && world.move_to(0, "workshop").error() == MoveRejection::already_at_location, "already at destination");
    check(std::ranges::none_of(world.advance().arrived, [](const auto& event) { return event.character == "resident-ada"; })
        && ada.cash == 100, "arrival does not repeat or pay");
}

void test_realtime_clock_and_400m_trip() {
    SimulationHost clock(native::read_package(native::default_package).definition);
    const auto session = clock.connect();
    static_cast<void>(clock.advance_real_time(60'000'000));
    check(clock.view(session).simulation_time_ms == 60'000, "60 real seconds yield 60 simulated seconds at 1x");
    check(clock.set_time_factor(session, 10).has_value(), "accept 10x factor");
    static_cast<void>(clock.advance_real_time(60'000'000));
    check(clock.view(session).simulation_time_ms == 660'000, "60 real seconds yield 600 simulated seconds at 10x");
    check(!clock.set_time_factor(session, 3) && clock.time_factor() == 10, "reject unsupported factor without changing it");
    check(clock.set_time_factor(session, 0).has_value(), "accept pause");
    static_cast<void>(clock.advance_real_time(60'000'000));
    check(clock.view(session).simulation_time_ms == 660'000, "paused real time is not accumulated");
    check(clock.set_time_factor(session, 1).has_value(), "resume without a time jump");
    static_cast<void>(clock.advance_real_time(60'000'000));
    check(clock.view(session).simulation_time_ms == 720'000, "resumed time begins at the same instant");

    const auto travel_at_factor = [](unsigned factor, std::uint64_t real_duration_us) {
        Navigation navigation({{"start", {0, 0}}, {"destination", {400000, 0}}},
            {{"four-hundred-meters", 0, 1, 400000, {{0, 0}, {400000, 0}}}});
        WorldDefinition definition{"clock-test", 2, std::move(navigation), 0, {{"destination", 1}},
            {{{.node = 0}, {.node = 0}, {.node = 0}}}, {0, 1}};
        definition.character_definitions = {{.id = "resident-ada", .name = "Ada", .resident = true}};
        definition.character_initial_states = {{{.node = 0}, 100, 0}};
        SimulationHost host(std::move(definition));
        const auto client = host.connect();
        check(host.execute(client, CommandKind::acquire, "resident-ada").has_value(), "acquire test traveler");
        check(host.execute(client, CommandKind::move_to, "resident-ada", "destination")->has_value(),
            "start 400m trip");
        check(host.view(client).controlled->travel->route.length == 400000
            && walking_duration_ms(400000) == 360000, "400m walk lasts six simulated minutes");
        check(host.set_time_factor(client, factor).has_value(), "set test travel factor");
        const auto before_arrival_us = factor == 60 ? real_duration_us - 10'000 : real_duration_us - 100'000;
        auto events = host.advance_real_time(before_arrival_us);
        check(events.arrived.empty() && host.view(client).controlled->travel.has_value(), "no early 400m arrival");
        events = host.advance_real_time(real_duration_us - before_arrival_us);
        check(std::ranges::count(events.arrived, std::string_view("resident-ada"), &EntityArrived::character) == 1,
            "400m trip arrives once at the fixed-step boundary");
        check(host.view(client).controlled->travel == std::nullopt, "arrival clears the trip");
        const auto later = host.advance_real_time(1'000'000).arrived;
        check(std::ranges::none_of(later, [](const auto& event) { return event.character == "resident-ada"; }),
            "arrival event does not repeat");
    };
    travel_at_factor(1, 360'000'000);
    travel_at_factor(60, 6'000'000);

    SimulationHost remainder(native::read_package(native::default_package).definition);
    const auto remainder_session = remainder.connect();
    static_cast<void>(remainder.advance_real_time(50'000));
    check(remainder.view(remainder_session).tick == 0, "subtick real-time remainder retained");
    check(remainder.set_time_factor(remainder_session, 60).has_value(), "switch factor with retained remainder");
    static_cast<void>(remainder.advance_real_time(50'000));
    check(remainder.view(remainder_session).tick == 30
        && remainder.view(remainder_session).simulation_time_ms == 3'000,
        "factor change applies only to elapsed time after the change and retains the old remainder");
}

WorldDefinition routine_fixture(unsigned work_end = 483) {
    Navigation graph({{"home", {0, 0}}, {"work", {66666, 0}}, {"other", {133332, 0}}},
        {{"home-work", 0, 1, 66666, {{0, 0}, {66666, 0}}},
         {"work-other", 1, 2, 66666, {{66666, 0}, {133332, 0}}}});
    WorldDefinition definition{"routines", 2, std::move(graph), 0,
        {{"home", 0}, {"work", 1}, {"other", 2}},
        {{{.node = 0}, {.node = 0}, {.node = 0}}}, {0, 1}};
    definition.character_definitions = {
        {.id = "z-worker", .name = "Worker", .resident = true, .home_location_id = "home",
         .job = JobDefinition{"work", {481, work_end}}, .sleep = TimeWindow{1320, 420}},
        {.id = "a-jobless", .name = "Jobless", .resident = true, .home_location_id = "home",
         .sleep = TimeWindow{1320, 420}},
    };
    definition.character_initial_states = {{{.node = 0}, 100, 50}, {{.node = 0}, 20, 10}};
    return definition;
}

void test_routines() {
    World world(routine_fixture());
    auto step = [&](int count) { MovementEvents last; while (count--) last = world.advance(); return last; };
    check(world.characters()[0].activity == Activity::idle, "initial activity without teleport");
    step(599);
    check(!world.characters()[0].travel, "no commute before shift");
    auto events = step(1);
    check(events.started.size() == 1 && events.started[0].tick == 600
        && world.characters()[0].activity == Activity::traveling, "commute at exact shift start");
    step(599);
    check(world.characters()[0].travel.has_value(), "no early arrival");
    events = step(1);
    check(events.arrived.size() == 1 && world.characters()[0].activity == Activity::working,
        "arrival starts work during shift");
    step(599);
    check(world.characters()[0].activity == Activity::working, "work until exclusive end");
    events = step(1);
    check(events.started.size() == 1 && world.characters()[0].activity == Activity::traveling,
        "homeward travel at shift end");
    events = step(600);
    check(events.arrived.size() == 1 && world.characters()[0].activity == Activity::idle
        && world.characters()[1].position == GraphPosition{.node = 0}, "arrival home and jobless stays home");
    step(501600); // 22:00
    check(world.characters()[0].activity == Activity::sleeping && world.characters()[1].activity == Activity::sleeping,
        "sleep starts at home");
    world.set_controlled(0, true);
    check(world.characters()[0].activity == Activity::idle, "acquire interrupts sleep immediately");
    world.set_controlled(0, false);
    step(1);
    check(world.characters()[0].activity == Activity::sleeping, "sleep resumes after release on next step");
    step(323999); // 07:00 next day
    check(world.characters()[0].activity == Activity::idle && world.game_minutes() == 1860,
        "sleep ends after midnight");

    World late(routine_fixture(482));
    MovementEvents all;
    for (int i = 0; i < 1200; ++i) all = late.advance();
    check(all.arrived.size() == 1 && all.started.size() == 1
        && late.characters()[0].activity == Activity::traveling
        && late.characters()[0].travel->location == "home", "late arrival returns home without working");

    SimulationHost host(routine_fixture());
    auto a = host.connect(); auto b = host.connect();
    using enum CommandKind;
    static_cast<void>(host.advance_real_time(120'000'000));
    check(host.view(a).characters[0].activity == Activity::working, "uncontrolled worker works");
    check(host.execute(a, acquire, "z-worker").has_value()
        && host.view(a).characters[0].activity == Activity::idle, "acquire stops working immediately");
    check(host.set_time_factor(a, 0).has_value(), "pause for lease test");
    check(host.execute(a, release, "z-worker").has_value(), "release while paused");
    static_cast<void>(host.advance_real_time(10'000'000));
    check(host.view(a).characters[0].activity == Activity::idle, "paused release does not replan");
    check(host.set_time_factor(a, 1).has_value(), "resume lease test");
    static_cast<void>(host.advance());
    check(host.view(a).characters[0].activity == Activity::working, "release resumes routine next step");
    check(host.execute(a, acquire, "z-worker").has_value()
        && host.execute(b, acquire, "a-jobless").has_value(), "two independent leases");
    check(host.execute(a, acquire, "a-jobless").error() == Rejection::character_busy
        && host.view(a).controlled->id == "z-worker", "failed switch retains lease");
    check(host.execute(a, move_to, "z-worker", "other")->has_value(), "manual trip");
    check(host.execute(a, release, "z-worker").has_value(), "release manual trip");
    static_cast<void>(host.advance_real_time(60'000'000));
    check(host.view(a).characters[0].travel && host.view(a).characters[0].travel->location == "home",
        "manual trip completes before routine resumes after shift");
    check(host.execute(a, acquire, "z-worker").has_value(), "acquire during travel");
    host.disconnect(a);
    static_cast<void>(host.advance_real_time(120'000'000));
    check(host.view(b).characters[0].activity == Activity::idle
        && host.view(b).characters[0].position == Position{0, 0}, "disconnect preserves trip and resumes at home");
    check(host.execute(b, acquire, "z-worker").has_value()
        && host.view(b).controlled->cash == 100, "atomic switch preserves values");

    SimulationHost one(routine_fixture()), split(routine_fixture());
    auto s = split.connect();
    static_cast<void>(one.advance_real_time(180'000'000));
    check(split.set_time_factor(s, 60).has_value(), "set accelerated time");
    for (int i = 0; i < 30; ++i) static_cast<void>(split.advance_real_time(100'000));
    auto o = one.connect();
    check(one.view(o).characters == split.view(s).characters, "partition and factor produce identical state");

    auto legacy_definition = routine_fixture();
    legacy_definition.character_definitions[0].home_location_id.reset();
    World legacy(std::move(legacy_definition));
    for (int i = 0; i < 2000; ++i) {
        const auto legacy_events = legacy.advance();
        check(legacy_events.started.empty() && legacy_events.arrived.empty(), "legacy resident has no routine");
    }
    check(legacy.characters()[0].position == GraphPosition{.node = 0}, "legacy position remains unchanged");

    auto ordered_definition = routine_fixture();
    ordered_definition.character_definitions[1].job = JobDefinition{"work", {481, 483}};
    World ordered(std::move(ordered_definition));
    for (int i = 0; i < 599; ++i) static_cast<void>(ordered.advance());
    const auto departures = ordered.advance();
    check(departures.started.size() == 2 && departures.started[0].character == "a-jobless"
        && departures.started[1].character == "z-worker", "routine departures use stable ID order");
    for (int i = 0; i < 599; ++i) {
        check(ordered.advance().started.empty(), "no repeated departure while traveling");
    }
    check(ordered.advance().started.empty(), "no repeated departure at destination");
}

void test_simulation() {
    SimulationHost host(native::read_package(native::default_package).definition);
    const auto left = host.connect();
    const auto right = host.connect();
    using enum CommandKind;
    check(host.execute(left, acquire, "ambient-01").error() == Rejection::not_eligible, "ambient acquire");
    check(host.execute(left, acquire, "resident-ada").has_value(), "first acquire");
    check(host.execute(right, acquire, "resident-ben").has_value(), "independent acquire");
    check(host.execute(right, acquire, "resident-ada").error() == Rejection::character_busy, "contended acquire");
    check(host.view(right).controlled->id == "resident-ben", "failed switch retains control");
    check(host.execute(right, move_to, "resident-ada", "cafe").error() == Rejection::not_controller
        && host.preview(right, "resident-ada", "cafe").error() == Rejection::not_controller, "movement authorization");
    check(host.execute(left, move_to, "resident-ada", "workshop")->has_value(), "Ada departs");
    check(host.execute(right, move_to, "resident-ben", "market")->has_value(), "Ben departs independently");
    const auto events = host.advance();
    const auto ambient = host.view(left).characters[2];
    check(std::ranges::count(events.started, std::string_view("ambient-01"), &MovementStarted::character) == 1
        && ambient.status == MovementStatus::traveling && ambient.travel && ambient.travel->traveled == 111,
        "ambient uses shared movement");
    check(host.execute(left, release, "resident-ada").has_value(), "release in transit");
    check(host.execute(right, acquire, "resident-ada").has_value(), "atomic switch in transit");
    auto view = host.view(right);
    check(!view.characters[1].occupied && view.characters[1].status == MovementStatus::traveling,
        "switch frees Ben and his journey continues");
    check(view.controlled->cash == 100 && view.controlled->travel->traveled == 111, "takeover retains travel and money");
    host.disconnect(right);
    static_cast<void>(host.advance_real_time(120'000'000));
    const auto reconnect = host.connect();
    check(reconnect != right && !host.view(reconnect).controlled, "new session receives no private state");
    check(host.execute(reconnect, acquire, "resident-ada").has_value(), "disconnect frees lease");
    view = host.view(reconnect);
    check(view.tick == 1201 && view.game_minutes == 482 && view.controlled->travel->traveled == 133444,
        "travel and world time progress with no controller");
    check(view.characters[1].status == MovementStatus::traveling || view.characters[1].status == MovementStatus::at_location,
        "Ben's journey and subsequent routine continue while unclaimed");
    check(host.execute(reconnect, acquire, "resident-ada").has_value(), "redundant acquire succeeds");
    check(host.view(reconnect).revision == view.revision, "redundant acquire is read only");
}

void test_protocol() {
    auto loaded = native::read_package(native::default_package);
    woc::protocol::Endpoint endpoint(std::move(loaded.definition), loaded.revision,
        loaded.semantic_hash, loaded.gameplay_hash);
    endpoint.open(1);
    auto receive = [&](const json& wire) { return endpoint.receive(1, wire.dump()); };
    auto request = [](int version, const char* type, const char* id, json payload = json::object()) {
        return json{{"protocolVersion", version}, {"type", type}, {"requestId", id}, {"payload", payload}};
    };
    auto content = [](const auto& delivery) { return json::parse(delivery.message); };

    const auto invalid = endpoint.receive(1, "{invalid");
    check(content(invalid.at(0))["payload"]["code"] == "INVALID_MESSAGE", "bad JSON");
    const auto incompatible = content(receive(request(3, "Hello", "old")).at(0));
    check(incompatible["protocolVersion"] == 3 && incompatible["payload"]["code"] == "UNSUPPORTED_VERSION",
        "old client can read its version rejection");
    const auto incompatible_v4 = content(receive(request(4, "Hello", "v4")).at(0));
    check(incompatible_v4["protocolVersion"] == 4 && incompatible_v4["payload"]["code"] == "UNSUPPORTED_VERSION",
        "v4 client can read its version rejection");
    check(content(receive(request(5, "SnapshotRequest", "first")).at(0))["payload"]["code"] == "HELLO_REQUIRED",
        "handshake required");

    const auto hello = receive(request(5, "Hello", "hello"));
    const auto capabilities = content(hello[0])["payload"]["capabilities"];
    check(hello.size() == 2 && content(hello[0])["type"] == "Welcome"
        && content(hello[0])["payload"]["worldSchemaVersion"] == 2
        && content(hello[0])["payload"]["worldRevision"] == 1
        && content(hello[0])["payload"]["semanticHash"] == loaded.semantic_hash
        && content(hello[0])["payload"]["gameplayHash"] == loaded.gameplay_hash
        && std::ranges::any_of(capabilities, [](const auto& value) { return value == "DebugTimeControl"; })
        && std::ranges::any_of(capabilities, [](const auto& value) { return value == "CharacterRoutines"; })
        && content(hello[1])["type"] == "Snapshot", "welcome and initial snapshot");
    check(content(hello[1])["payload"]["simulationTimeMs"] == 0
        && content(hello[1])["payload"]["gameTimeMs"] == 28'800'000
        && content(hello[1])["payload"]["timeFactor"] == 1, "snapshot carries authoritative clock state");
    check(!content(hello[1]).contains("requestId") && content(hello[1])["streamSeq"] == 6,
        "initial snapshot has sequence but no correlation ID");
    const auto public_characters = content(hello[1])["payload"]["characters"];
    check(public_characters[0]["tier"] == "Resident" && public_characters[0]["activity"] == "Idle"
        && public_characters[2]["tier"] == "Ambient" && public_characters[2]["activity"] == "Idle"
        && !public_characters[0].contains("attributes") && !public_characters[0].contains("job"),
        "public summaries include activity and tier but no private character data");

    auto acquire = request(5, "Command", "acquire", {{"action", "AcquireCharacter"}, {"characterId", "resident-ada"}});
    acquire["sessionId"] = "session-42";
    check(content(receive(acquire).at(0))["payload"]["code"] == "INVALID_MESSAGE", "reject forged session");
    acquire.erase("sessionId");
    const auto control = receive(acquire);
    check(control.size() == 2 && content(control[1])["payload"]["baseRevision"] == 0, "acquire delta");
    const auto private_character = content(control[1])["payload"]["controlled"];
    check(private_character["bankBalance"] == 0 && private_character["homeLocationId"] == "apartments"
        && private_character["job"]["workLocationId"] == "cafe"
        && private_character["sleep"]["startMinute"] == 1320
        && private_character["attributes"]["strength"] == 50
        && private_character["relationshipIds"].empty(), "controlled projection includes private character data");

    auto booking = json{{"characterId", "resident-ada"}, {"locationId", "workshop"}};
    const auto preview = receive(request(5, "RoutePreview", "preview", booking));
    check(content(preview[0])["payload"]["route"]["durationMs"] == 219267,
        "route preview reports exact simulated milliseconds");
    check(preview.size() == 1 && content(preview[0])["payload"]["positionRevision"] == 0, "read-only preview");
    booking["action"] = "MoveTo";
    auto action = request(5, "Command", "action", booking);
    action["payload"]["durationMs"] = 0;
    check(content(receive(action).at(0))["payload"]["code"] == "INVALID_MESSAGE", "reject client time");
    action["payload"].erase("durationMs");
    const auto departure = receive(action);
    check(departure.size() == 2 && content(departure[1])["payload"]["controlled"]["travel"]["route"]
        == content(preview[0])["payload"]["route"], "authoritative departure matches fresh preview");
    const auto replay = receive(action);
    check(replay.size() == 1 && content(replay[0])["payload"]["revision"] == 2, "retry does not mutate");
    action["payload"]["locationId"] = "cafe";
    check(content(receive(action).at(0))["payload"]["code"] == "REQUEST_ID_REUSED", "detect changed destination retry");
    action["payload"]["locationId"] = "workshop";
    action["payload"]["characterId"] = "resident-ben";
    check(content(receive(action).at(0))["payload"]["code"] == "REQUEST_ID_REUSED", "detect changed character retry");

    const auto update = content(endpoint.tick().at(0));
    const auto payload = update["payload"];
    check(update["type"] == "Delta" && update["worldTick"] == 1, "tick delta");
    check(payload["characters"].size() >= 2 && payload["controlled"]["cash"] == 100
        && payload["controlled"]["travel"]["remainingMs"] == 219167
        && payload["characters"][0]["travel"]["progressMm"] == 111,
        "delta updates public routes and private travel time");

    const auto set_speed = [&](const char* id, int factor) {
        return receive(request(5, "Command", id, {{"action", "SetTimeFactor"}, {"factor", factor}}));
    };
    const auto changed_factor = set_speed("speed-10", 10);
    check(changed_factor.size() == 2 && content(changed_factor[0])["payload"]["accepted"]
        && content(changed_factor[1])["payload"]["timeFactor"] == 10, "time-factor command confirms host state");
    const auto invalid_factor = set_speed("speed-invalid", 3);
    check(invalid_factor.size() == 1 && content(invalid_factor[0])["payload"]["accepted"] == false
        && content(invalid_factor[0])["payload"]["code"] == "INVALID_TIME_FACTOR",
        "host rejects arbitrary time factors");
    const auto confirmed = receive(request(5, "SnapshotRequest", "confirmed-factor"));
    check(content(confirmed[0])["payload"]["timeFactor"] == 10,
        "rejected factor leaves the confirmed world setting untouched");
}

void test_activity_projection_without_movement() {
    auto loaded = native::read_package(native::default_package);
    const auto work_access = loaded.definition.locations.at("cafe");
    loaded.definition.character_initial_states[0].position = woc::GraphPosition{.node = work_access};
    woc::protocol::Endpoint endpoint(std::move(loaded.definition), loaded.revision,
        loaded.semantic_hash, loaded.gameplay_hash);
    endpoint.open(1);
    const auto hello = endpoint.receive(1,
        R"({"protocolVersion":5,"type":"Hello","requestId":"hello","payload":{}})");
    const auto initial = json::parse(hello.at(1).message)["payload"]["characters"];
    const auto ada_before = *std::ranges::find_if(initial, [](const auto& character) {
        return character["id"] == "resident-ada";
    });
    const auto deltas = endpoint.tick();
    const auto delta = json::parse(deltas.at(0).message);
    const auto ada_after = *std::ranges::find_if(delta["payload"]["characters"], [](const auto& character) {
        return character["id"] == "resident-ada";
    });
    check(ada_before["activity"] == "Idle" && ada_after["activity"] == "Working"
        && ada_after["status"] == ada_before["status"] && ada_after["position"] == ada_before["position"]
        && ada_after["travel"].is_null(), "activity-only change is included in the public delta");
}

}

int main() {
    std::ifstream input("content/gameplay-hash-vectors.json");
    const auto vectors = json::parse(input);
    for (const auto& vector : vectors) {
        std::vector<std::pair<std::string, std::string>> modules;
        for (const auto& module : vector.at("modules")) modules.emplace_back(module.at("role"), module.at("sha256"));
        check(content::gameplay_hash(modules) == vector.at("hash").get<std::string>(), "gameplay hash vector");
    }
    test_routing();
    test_content();
    test_movement();
    test_realtime_clock_and_400m_trip();
    test_routines();
    test_simulation();
    test_protocol();
    test_activity_projection_without_movement();
}
