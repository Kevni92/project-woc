local function geometry_column(kind)
    return { column = 'geom', type = kind, projection = 4326 }
end

local features = osm2pgsql.define_table({
    schema = 'geo_flex', name = 'feature',
    ids = { type = 'any', type_column = 'osm_type', id_column = 'osm_id' },
    columns = {
        { column = 'layer', type = 'text', not_null = true },
        { column = 'tags', type = 'jsonb', not_null = true },
        geometry_column('geometry')
    }
})
local routing_ways = osm2pgsql.define_table({
    schema = 'geo_flex', name = 'routing_way',
    ids = { type = 'way', id_column = 'osm_id', create_index = 'primary_key' },
    columns = {
        { column = 'nodes', type = 'jsonb', not_null = true },
        { column = 'tags', type = 'jsonb', not_null = true },
        geometry_column('linestring')
    }
})
local routing_relations = osm2pgsql.define_table({
    schema = 'geo_flex', name = 'routing_relation',
    ids = { type = 'relation', id_column = 'osm_id', create_index = 'primary_key' },
    columns = {
        { column = 'members', type = 'jsonb', not_null = true },
        { column = 'tags', type = 'jsonb', not_null = true }
    },
    indexes = {}
})
local routing_nodes = osm2pgsql.define_table({
    schema = 'geo_flex', name = 'routing_tagged_node',
    ids = { type = 'node', id_column = 'osm_id', create_index = 'primary_key' },
    columns = {
        { column = 'tags', type = 'jsonb', not_null = true },
        geometry_column('point')
    }
})

local path_classes = {
    footway = true, path = true, cycleway = true, bridleway = true,
    pedestrian = true, steps = true, track = true, corridor = true
}
local poi_keys = {
    'amenity', 'shop', 'tourism', 'leisure', 'historic', 'office',
    'healthcare', 'craft', 'emergency'
}
local routing_node_keys = {
    'barrier', 'highway', 'access', 'foot', 'vehicle', 'motor_vehicle',
    'bicycle', 'ford', 'entrance', 'layer', 'level', 'railway', 'crossing',
    'traffic_calming', 'oneway'
}
local relevant_relation_types = {
    restriction = true, route = true, connectivity = true,
    destination_sign = true, route_master = true
}

local function has_any(tags, keys)
    for _, key in ipairs(keys) do
        if tags[key] then return true end
    end
    return false
end

local function has_address(tags)
    for key, _ in pairs(tags) do
        if key:sub(1, 5) == 'addr:' then return true end
    end
    return false
end

local function emit(object, layer, geom)
    local row, message = features:insert({ layer = layer, tags = object.tags, geom = geom })
    if row == false then error(tostring(message)) end
end

local function is_transport(tags)
    return tags.railway or tags.public_transport or tags.aeroway
        or tags.route == 'ferry' or tags.man_made == 'pier'
        or tags.amenity == 'ferry_terminal' or tags.amenity == 'parking'
        or tags.highway == 'bus_stop' or (tags.highway and tags.area == 'yes')
        or tags.barrier
end

local function common(object, geom)
    local tags = object.tags
    if has_any(tags, poi_keys) then emit(object, 'poi', geom) end
    if has_address(tags) then emit(object, 'address', geom) end
    if is_transport(tags) then emit(object, 'transport', geom) end
end

local function areas(object, geom)
    local tags = object.tags
    if (tags.building and tags.building ~= 'no')
        or (tags['building:part'] and tags['building:part'] ~= 'no') then
        emit(object, 'building', geom)
    end
    if tags.landuse or tags.leisure == 'park' or tags.leisure == 'nature_reserve'
        or tags.natural == 'wood' or tags.natural == 'scrub'
        or tags.natural == 'grassland' or tags.natural == 'wetland'
        or tags.natural == 'heath' or tags.natural == 'sand' then
        emit(object, 'landuse', geom)
    end
end

local function water(object, geom)
    local tags = object.tags
    if tags.water or tags.waterway or tags.natural == 'water'
        or tags.natural == 'coastline' or tags.landuse == 'reservoir'
        or tags.landuse == 'basin' then
        emit(object, 'water', geom)
    end
end

function osm2pgsql.process_node(object)
    local point = object:as_point()
    common(object, point)
    water(object, point)
    if has_any(object.tags, routing_node_keys) then
        routing_nodes:insert({ tags = object.tags, geom = point })
    end
end

function osm2pgsql.process_way(object)
    local tags = object.tags
    local line = object:as_linestring()
    local area
    if object.is_closed and tags.area ~= 'no' then area = object:as_polygon() end
    if area then areas(object, area) end

    local detail = area
    if not detail or ((tags.highway or tags.railway or tags.waterway) and tags.area ~= 'yes') then
        detail = line
    end
    common(object, detail)

    local water_geom = line
    if area and (tags.water or tags.natural == 'water' or tags.landuse == 'reservoir'
        or tags.landuse == 'basin' or tags.waterway == 'riverbank' or tags.area == 'yes') then
        water_geom = area
    end
    water(object, water_geom)

    if tags.highway and tags.area ~= 'yes' then
        emit(object, path_classes[tags.highway] and 'path' or 'road', line)
    end

    if (tags.highway and tags.area ~= 'yes') or tags.railway or tags.route == 'ferry' then
        routing_ways:insert({ nodes = object.nodes, tags = tags, geom = line })
    end
end

local function relation_members(object)
    local members = {}
    for _, member in ipairs(object.members) do
        local member_type = string.upper(member.type)
        if member_type ~= 'N' and member_type ~= 'W' and member_type ~= 'R' then
            error('Unbekannter OSM-Relationstyp: ' .. tostring(member.type))
        end
        table.insert(members, {
            type = member_type,
            key = tostring(member.ref),
            role = member.role or ''
        })
    end
    return members
end

function osm2pgsql.process_relation(object)
    local tags = object.tags
    if relevant_relation_types[tags.type] or tags.restriction then
        routing_relations:insert({ members = relation_members(object), tags = tags })
    end

    if tags.type == 'multipolygon' or tags.type == 'boundary' then
        local polygon = object:as_multipolygon()
        areas(object, polygon)
        common(object, polygon)
        water(object, polygon)
    elseif tags.type == 'route' then
        emit(object, 'transport', object:as_multilinestring())
    end
end
