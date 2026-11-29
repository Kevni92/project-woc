#include "content/world_package.hpp"
#include "content/city.hpp"
#include "schemas.hpp"

#include <nlohmann/json-schema.hpp>
#include <picosha2.h>
#include <algorithm>
#include <set>
#include <stdexcept>

namespace woc::content {
namespace {

using Json = nlohmann::json;
using Validator = nlohmann::json_schema::json_validator;

std::array<double, 4> bounds_of(const Json& bounds) {
    return {bounds.at("minX").get<double>(), bounds.at("maxX").get<double>(),
            bounds.at("minZ").get<double>(), bounds.at("maxZ").get<double>()};
}

Json validate_json(std::string_view bytes, const Validator& validator, std::string_view filename) {
    try {
        auto document = Json::parse(bytes);
        validator.validate(document);
        return document;
    } catch (const std::exception& error) {
        throw std::invalid_argument("WORLD_PACKAGE_SCHEMA: " + std::string(filename) + ": " + error.what());
    }
}

Json validate_gameplay_json(std::string_view bytes, const Validator& validator, std::string_view filename) {
    Json document;
    try {
        document = Json::parse(bytes);
        validator.validate(document);
        return document;
    } catch (const std::exception& error) {
        const std::string detail = error.what();
        std::string id = "*";
        const auto marker = detail.find("/characters/");
        if (marker != std::string::npos && document.is_object() && document.contains("characters") && document["characters"].is_array()) {
            const auto begin = marker + std::string_view("/characters/").size();
            const auto end = detail.find_first_not_of("0123456789", begin);
            if (end != begin) {
                try {
                    const auto index = std::stoull(detail.substr(begin, end - begin));
                    const auto& entries = document.at("characters");
                    if (index < entries.size() && entries.at(index).is_object()) {
                        const auto& entry = entries.at(index);
                        const auto key = entry.contains("characterId") ? "characterId" : "id";
                        if (entry.contains(key) && entry.at(key).is_string()) id = entry.at(key).get<std::string>();
                    }
                } catch (const std::exception&) {}
            }
        }
        throw std::invalid_argument("WORLD_PACKAGE_SCHEMA: " + std::string(filename) + ": " + id + ": " + detail);
    }
}

void verify_bytes(const PackageFile& file, std::string_view bytes) {
    if (bytes.size() != file.bytes) throw std::invalid_argument("WORLD_PACKAGE_SIZE_MISMATCH: " + file.path);
    if (picosha2::hash256_hex_string(bytes.begin(), bytes.end()) != file.sha256) {
        throw std::invalid_argument("WORLD_PACKAGE_HASH_MISMATCH: " + file.path);
    }
}

Json validate_visual(const PackageManifest& manifest, std::string_view bytes) {
    const auto& file = manifest.file(FileRole::visual);
    verify_bytes(file, bytes);
    static const Validator validator(Json::parse(schemas::visual));
    static const Validator validator_v2(Json::parse(schemas::visual_v2));
    const auto visual = validate_json(bytes, manifest.schema_version == 3 ? validator_v2 : validator, file.path);
    if (visual.at("worldId") != manifest.world_id || visual.at("worldVersion") != manifest.schema_version
        || visual.value("revision", 1u) != manifest.visual_revision) {
        throw std::invalid_argument("WORLD_PACKAGE_IDENTITY_MISMATCH: visual.json");
    }
    return visual;
}

}

std::string gameplay_hash(const std::vector<std::pair<std::string, std::string>>& verified_modules) {
    auto modules = verified_modules;
    std::ranges::sort(modules, {}, &std::pair<std::string, std::string>::first);
    std::string input;
    for (const auto& [role, hash] : modules) input += role + ":" + hash + "\n";
    return picosha2::hash256_hex_string(input.begin(), input.end());
}

PackageManifest parse_manifest(std::string_view bytes) {
    if (bytes.size() > max_manifest_bytes) throw std::invalid_argument("WORLD_PACKAGE_SIZE_LIMIT: manifest.json");
    static const Validator validator(Json::parse(schemas::package));
    const auto document = validate_json(bytes, validator, "manifest.json");
    PackageManifest manifest{
        document.at("worldId"), document.at("displayName"), document.at("worldSchemaVersion"),
        document.at("worldRevision"), document.at("visualRevision"), document.at("semanticHash"),
        bounds_of(document.at("bounds")), {},
    };
    for (const auto& module : document.value("modules", Json::array())) {
        const auto role = module.at("role").get<std::string>();
        if ((role != "characters" && role != "initial-state") || module.at("schemaVersion") != 1
            || module.at("capability") != "character-routines" || module.at("path") != "gameplay/" + role + ".json") {
            throw std::invalid_argument("WORLD_PACKAGE_UNSUPPORTED_MODULE: " + role);
        }
        if (!manifest.modules.emplace(role, PackageFile{module.at("path"), module.at("bytes"), module.at("sha256")}).second)
            throw std::invalid_argument("WORLD_PACKAGE_DUPLICATE_MODULE: " + role);
    }
    if (!manifest.modules.empty() && manifest.modules.size() != 2)
        throw std::invalid_argument("WORLD_PACKAGE_MISSING_MODULE: characters/initial-state");
    const auto& [min_x, max_x, min_z, max_z] = manifest.bounds;
    if (min_x >= max_x || min_z >= max_z) throw std::invalid_argument("WORLD_PACKAGE_BOUNDS: manifest.json");

    constexpr std::array keys{"world", "visual", "theme", "provenance"};
    const std::array versions{manifest.schema_version, manifest.schema_version - 1, 1u, 1u};
    for (std::size_t index = 0; index < keys.size(); ++index) {
        const auto& file = document.at("files").at(keys[index]);
        auto descriptor_version = file.value("schemaVersion", manifest.schema_version == 2 ? versions[index] : 0u);
        if (descriptor_version != versions[index]) {
            throw std::invalid_argument("WORLD_PACKAGE_SCHEMA: incompatible file version: " + file.at("path").get<std::string>());
        }
        manifest.files[index] = {file.at("path"), file.at("bytes"), file.at("sha256")};
    }
    if (manifest.file(FileRole::world).sha256 != manifest.semantic_hash) {
        throw std::invalid_argument("WORLD_PACKAGE_HASH_MISMATCH: manifest semanticHash");
    }
    return manifest;
}

LoadedWorld load_world(const PackageManifest& manifest, std::string_view bytes,
                       std::optional<std::string_view> visual_bytes,
                       const std::map<std::string, std::string, std::less<>>& module_bytes) {
    verify_bytes(manifest.file(FileRole::world), bytes);
    Json document;
    auto definition = [&] {
        try {
            document = validate_city_json(bytes);
            if (document.at("id") != manifest.world_id || document.at("version") != manifest.schema_version
                || document.at("name") != manifest.display_name || bounds_of(document.at("bounds")) != manifest.bounds) {
                throw std::invalid_argument("manifest identity or bounds differ from world.json");
            }
            return parse_city(document);
        } catch (const std::exception& error) {
            throw std::invalid_argument(std::string("WORLD_PACKAGE_INVALID_WORLD: ") + error.what());
        }
    }();
    if (visual_bytes) {
        const auto visual = validate_visual(manifest, *visual_bytes);
        if (manifest.schema_version == 3) validate_visual_v2(document, visual);
    }
    std::vector<std::pair<std::string, std::string>> verified;
    if (module_bytes.size() != manifest.modules.size()) throw std::invalid_argument("WORLD_PACKAGE_MISSING_MODULE_BYTES");
    for (const auto& [role, file] : manifest.modules) {
        const auto it = module_bytes.find(role);
        if (it == module_bytes.end()) throw std::invalid_argument("WORLD_PACKAGE_MISSING_MODULE: " + role);
        verify_bytes(file, it->second);
        verified.emplace_back(role, file.sha256);
    }
    if (!manifest.modules.empty()) {
        static const Validator character_schema(Json::parse(schemas::characters));
        static const Validator state_schema(Json::parse(schemas::initial_state));
        const auto definitions = validate_gameplay_json(module_bytes.at("characters"), character_schema, "gameplay/characters.json");
        const auto states = validate_gameplay_json(module_bytes.at("initial-state"), state_schema, "gameplay/initial-state.json");
        const auto fail = [](std::string_view file, const std::string& id, std::string_view field) {
            throw std::invalid_argument("WORLD_PACKAGE_INVALID_CONTENT: gameplay/" + std::string(file) + ".json: " + id + ": " + std::string(field));
        };
        auto& nav = definition.navigation;
        const auto node = [&](const std::string& id, const std::string& character, std::string_view field) {
            const auto it = std::ranges::find(nav.nodes(), id, &Node::id);
            if (it == nav.nodes().end()) fail("characters", character, field);
            return static_cast<NodeIndex>(it - nav.nodes().begin());
        };
        definition.character_definitions.clear();
        definition.character_initial_states.clear();
        std::set<std::string> ids;
        bool has_resident = false;
        for (const auto& entry : definitions.at("characters")) {
            CharacterDefinition character;
            character.id = entry.at("id"); character.name = entry.at("name");
            if (!ids.insert(character.id).second) fail("characters", character.id, "id");
            character.resident = entry.at("tier") == "Resident";
            if (character.resident) {
                has_resident = true;
                character.home_location_id = entry.at("homeLocationId").get<std::string>();
                if (!definition.locations.contains(*character.home_location_id)) fail("characters", character.id, "homeLocationId");
                const auto& sleep = entry.at("sleep");
                character.sleep = TimeWindow{sleep.at("startMinute"), sleep.at("endMinute")};
                if (character.sleep->start == character.sleep->end) fail("characters", character.id, "sleep");
                const auto& job = entry.at("job");
                if (!job.is_null()) {
                    character.job = JobDefinition{job.at("workLocationId"), {job.at("startMinute"), job.at("endMinute")}};
                    if (!definition.locations.contains(character.job->work_location_id)) fail("characters", character.id, "job.workLocationId");
                    const auto [start, end] = character.job->hours;
                    if (start >= end) fail("characters", character.id, "job");
                    const auto [ss, se] = *character.sleep;
                    for (unsigned minute = start; minute < end; ++minute)
                        if (ss < se ? minute >= ss && minute < se : minute >= ss || minute < se)
                            fail("characters", character.id, "job/sleep");
                }
                const auto& attributes = entry.at("attributes");
                character.attributes = {attributes.at("strength"), attributes.at("endurance"), attributes.at("focus"), attributes.at("intelligence")};
                character.relationship_ids = entry.at("relationshipIds").get<std::vector<std::string>>();
            } else {
                const auto& patrol = entry.at("patrolNodeIds");
                character.patrol = std::array{node(patrol.at(0), character.id, "patrolNodeIds"), node(patrol.at(1), character.id, "patrolNodeIds")};
            }
            definition.character_definitions.push_back(std::move(character));
        }
        if (!has_resident) fail("characters", "*", "tier");
        for (const auto& character : definition.character_definitions)
            for (const auto& other : character.relationship_ids)
                if (other == character.id || !ids.contains(other)) fail("characters", character.id, "relationshipIds");
        std::map<std::string, CharacterInitialState, std::less<>> initial;
        for (const auto& entry : states.at("characters")) {
            const auto id = entry.at("characterId").get<std::string>();
            const auto found = std::ranges::find(definition.character_definitions, id, &CharacterDefinition::id);
            if (found == definition.character_definitions.end() || initial.contains(id)) fail("initial-state", id, "characterId");
            if (found->resident != entry.contains("cash") || found->resident != entry.contains("bankBalance"))
                fail("initial-state", id, "cash/bankBalance");
            const auto& pos = entry.at("position");
            GraphPosition position{};
            if (pos.contains("node")) {
                const auto it = std::ranges::find(nav.nodes(), pos.at("node").get<std::string>(), &Node::id);
                if (it == nav.nodes().end()) fail("initial-state", id, "position.node");
                position.node = static_cast<NodeIndex>(it - nav.nodes().begin());
            } else {
                const auto it = std::ranges::find(nav.edges(), pos.at("edge").get<std::string>(), &Edge::id);
                if (it == nav.edges().end()) fail("initial-state", id, "position.edge");
                position.edge = static_cast<EdgeIndex>(it - nav.edges().begin());
                position.offset = pos.at("offsetMm");
            }
            if (!nav.valid(position)) fail("initial-state", id, "position");
            initial.emplace(id, CharacterInitialState{position, entry.value("cash", std::int64_t{}), entry.value("bankBalance", std::int64_t{})});
        }
        for (const auto& character : definition.character_definitions) {
            const auto it = initial.find(character.id);
            if (it == initial.end()) fail("initial-state", character.id, "characterId");
            definition.character_initial_states.push_back(it->second);
        }
    }
    return {std::move(definition), manifest.revision, manifest.semantic_hash, gameplay_hash(verified)};
}

void validate_presentation_file(const PackageManifest& manifest, FileRole role, std::string_view bytes) {
    if (role == FileRole::visual) {
        validate_visual(manifest, bytes);
        return;
    }
    const auto& file = manifest.file(role);
    verify_bytes(file, bytes);
    switch (role) {
    case FileRole::visual: break;
    case FileRole::theme: {
        static const Validator validator(Json::parse(schemas::theme));
        validate_json(bytes, validator, file.path);
        break;
    }
    case FileRole::provenance: {
        static const Validator validator(Json::parse(schemas::provenance));
        validate_json(bytes, validator, file.path);
        break;
    }
    case FileRole::world:
        throw std::logic_error("Use load_world for semantic package data");
    }
}

}
