local app = require("./common.luau")
local profile, data, warning, last, watched
local favorites, hits = {}, {}
local busy, retry, serial = false, false, 0
local browsing, query, page, expanded = false, "", 1, nil
local PAGE = 30
local draw, refresh

local function fold(s)
    -- Luau string.lower only folds ASCII. Handle А–Я without patterns over partial UTF-8 bytes.
    s = s:lower():gsub("Ё", "ё"):gsub("\208[\144-\175]", function(c) return utf8.char(utf8.codepoint(c)+32) end)
    return (s:gsub("[%s+]", ""))
end

local function favoriteFile() return profile .. "-favorites.json" end

local function readFavorites()
    local raw = app.read(favoriteFile())
    if raw then
        local saved = noctalia.json.decode(raw)
        if type(saved) == "table" and type(saved.ids) == "table" then return saved.ids end
        warning = "Не удалось прочитать избранное"
    end
    local defaults = {}
    for _, row in ipairs(data.rows) do
        if row.rank then table.insert(defaults, row) end
    end
    table.sort(defaults, function(a,b) return a.rank < b.rank end)
    local ids = {}
    for _, row in ipairs(defaults) do table.insert(ids, row.id) end
    return ids
end

local function filter()
    hits = {}
    if not data then return end
    local q = fold(query)
    local starred = {}
    for i, id in ipairs(favorites) do starred[id] = i end
    local exact, chord = {}, "|"..q.."|"
    for _, row in ipairs(data.rows) do
        row.favorite = starred[row.id]
        if not browsing then
            if row.favorite then table.insert(hits, row) end
        elseif q == "" then
            table.insert(hits, row)
        elseif row.index:find(q, 1, true) then
            table.insert(row.index:find(chord, 1, true) and exact or hits, row)
        end
    end
    if not browsing then table.sort(hits, function(a,b) return a.favorite < b.favorite end) end
    if #exact > 0 then
        for _, row in ipairs(hits) do table.insert(exact, row) end
        hits = exact
    end
    page = math.max(1, math.min(page, math.ceil(#hits / PAGE)))
end

local function star(row)
    local ids = {}
    for _, id in ipairs(favorites) do if id ~= row.id then table.insert(ids, id) end end
    if not row.favorite then table.insert(ids, 1, row.id) end
    if app.save(favoriteFile(), noctalia.json.encode({ids=ids})) then
        favorites, expanded = ids, nil
        filter()
    else
        warning = "Не удалось сохранить избранное"
    end
    draw()
end

local function catalog(open)
    browsing, query, page, expanded = open, "", 1, nil
    noctalia.layer.configure("sheet", {keyboard=open and "on_demand" or "none"})
    filter()
    draw()
end

local function label(s, size, color, weight, maxWidth)
    return ui.label({text=s, fontSize=size, color=color or "on_surface", fontWeight=weight or "normal",
        maxLines=1, maxWidth=maxWidth})
end

local function button(key, glyph, action, text, enabled)
    return ui.button({key=key, glyph=glyph, text=text, variant=text and "primary" or "ghost",
        controlSize="sm", glyphSize=16, fontSize=13, onClick=action, enabled=enabled ~= false})
end

local function cap(s)
    return ui.row({align="center", justify="center", paddingH=6, height=22, minWidth=23,
        radius=6, fill="primary/0.12", border="primary/0.22", borderWidth=1}, {
        label(s, 12, "primary", "bold", 144)})
end

local function binding(row)
    local open = expanded == row.id
    local info = row.group .. (row.custom and "  ·  своё" or "")
    local title = {label(open and info or row.title, 13, open and "primary" or "on_surface", "medium")}
    if browsing and not open then table.insert(title, label(info, 11, "on_surface_variant")) end
    local caps, chord = {}, row.keys[1]
    if (utf8.len(chord) > 15 and not chord:find("Колесо",1,true)) or chord:find("++", 1, true) or chord:sub(-1) == "+" then
        table.insert(caps, cap(chord))
    else
        for k in chord:gmatch("[^+]+") do table.insert(caps, cap(k)) end
    end
    if #row.keys > 1 then table.insert(caps, label("+"..(#row.keys-1), 11, "on_surface_variant")) end
    local main = ui.row({gap=5, align="center", height=browsing and 43 or 31, paddingH=1}, {
        button("star-"..row.id, row.favorite and "star-filled" or "star", function() star(row) end),
        ui.row({align="center", gap=5, flexGrow=1, onClick=function()
            if open then expanded=nil else expanded=row.id end
            draw()
        end}, {
            ui.column({gap=1, flexGrow=1, clip=true}, title),
            ui.row({gap=3, align="center"}, caps),
        }),
    })
    local contents = {main}
    if open then
        local details = {ui.label({text=row.title, fontSize=13, maxLines=3})}
        if #row.keys>1 or utf8.len(chord)>15 then
            table.insert(details, ui.label({text=table.concat(row.keys, "   /   "), color="primary", fontSize=13, maxLines=5}))
        end
        if row.hint and row.hint~=row.title then
            table.insert(details, ui.label({text=row.hint, color="on_surface_variant", fontSize=11, maxLines=3}))
        end
        table.insert(contents, ui.column({paddingH=10, paddingV=5, gap=3}, details))
    end
    return ui.column({key=row.id, radius=8, fill=open and "surface_container_high" or "surface_container"}, contents)
end

local function turn(delta)
    page, expanded = page+delta, nil
    draw()
end

draw = function()
    local icon = app.icon(profile)
    local logo = icon and ui.image({key=profile, path=icon, width=25, height=25, fit="contain"})
        or ui.glyph({name="keyboard", size=23, color="primary"})
    local switch = browsing and button("back", "arrow-left", function() catalog(false) end, "Назад")
        or button("browse", "search", function() catalog(true) end, "Все")
    local subtitle = browsing and "Все сочетания" or "Избранное"
    if data then subtitle=subtitle.."  ·  "..#hits end
    local nodes = {
        ui.row({gap=5, align="center"}, {
            logo, ui.column({gap=1, flexGrow=1}, {
                label(app.titles[profile], 17, "on_surface", "bold"), label(subtitle, 11, "on_surface_variant")}),
            switch, button("refresh", "refresh", function() refresh(true) end, nil, not busy),
            button("close", "x", app.close),
        }),
    }
    if browsing then
        table.insert(nodes, ui.input({key="search", value=query, focus=true, placeholder="Команда, клавиши или режим…",
            controlSize="sm", onChange=function(s)
                query, page, expanded = s, 1, nil
                filter(); draw()
            end}))
    end
    local body = {}
    for i=(page-1)*PAGE+1,math.min(page*PAGE, #hits) do table.insert(body, binding(hits[i])) end
    if #body == 0 then
        local empty = busy and "Читаю назначения…" or (browsing and "Совпадений нет" or "В разделе «Все» отметь команды звёздочкой")
        table.insert(body, ui.column({padding=12, align="center"}, {
            ui.label({text=empty, color="on_surface_variant", fontSize=13, maxLines=2})}))
    end
    local listKey = profile .. (browsing and "-all-"..query or "-favorites") .. page
    table.insert(nodes, ui.scroll({key=listKey, gap=2, flexGrow=1, revealKey=expanded}, body))
    local bottom = {ui.glyph({name="pinned", size=14, color="primary"}),
        label(warning or (busy and "Обновляю…") or (data and data.source or "Нет данных"),
            11, warning and "error" or "on_surface_variant", "medium", #hits > PAGE and 205 or 308)}
    if #hits > PAGE then
        table.insert(bottom, ui.spacer({flexGrow=1}))
        table.insert(bottom, button("prev", "chevron-left", function() turn(-1) end, nil, page>1))
        table.insert(bottom, label(page.." / "..math.ceil(#hits/PAGE), 11))
        table.insert(bottom, button("next", "chevron-right", function() turn(1) end, nil, page*PAGE<#hits))
    end
    table.insert(nodes, ui.row({gap=4, align="center", paddingH=2}, bottom))
    local count = data and math.max(2,math.min(9,#hits)) or 3
    local height = browsing and 414 or (116+33*count + (expanded and 52 or 0))
    layer.render(ui.column({width=366, height=height, padding=12, gap=9, fill="surface", radius=16,
        border="outline_variant", borderWidth=1, clip=true}, nodes))
end

local function fileStamp()
    local f = data and data.watch and noctalia.fileInfo(data.watch)
    return f and (f.mtime .. ":" .. f.size) or "-"
end

refresh = function(force)
    if busy then return end
    serial = serial + 1
    local id = serial
    local argv = {"/usr/bin/python3", "-IB", noctalia.pluginDir() .. "/keys.py", profile}
    if profile == "blender" then
        table.insert(argv, app.dir or "")
        if force then table.insert(argv, "force") end
    end
    busy = true
    if force or not data then draw() end
    local function done(result)
        if serial ~= id then return end
        busy = false
        local raw = result.exitCode == 0 and not result.stdoutTruncated and result.stdout
        if raw and raw == last and not force and not warning then return end
        local nextData = raw and noctalia.json.decode(raw)
        if type(nextData) == "table" and type(nextData.rows) == "table" then
            data, last, warning = nextData, raw, nextData.warning
            retry = profile == "blender" and nextData.warning ~= nil
            watched = fileStamp()
            favorites = readFavorites()
            filter()
        else
            retry = profile == "blender"
            warning = data and "Не удалось обновить · прежние данные" or "Не удалось прочитать назначения"
        end
        draw()
    end
    if not noctalia.runAsync(argv, done, 14000) then done({exitCode=-1}) end
end

local function load(name)
    if name == profile then return end
    if browsing then noctalia.layer.configure("sheet", {keyboard="none"}) end
    profile, data, last, warning, busy, retry = name, nil, nil, nil, false, false
    browsing, page, query, expanded, hits = false, 1, "", nil, {}
    refresh(false)
end

function update()
    -- A failed scan can leave a cache with the current signature.
    if profile == "system" or not data or retry or watched ~= fileStamp() then refresh(retry) end
end

function onIpc(event)
    if event == "status" then
        noctalia.log("Hotkeys sheet: "..profile.." rows="..(data and #data.rows or 0).." visible="..#hits
            .." mode="..(browsing and "catalog" or "favorites").." warning="..tostring(warning ~= nil))
    end
end

noctalia.setUpdateInterval(15000)
noctalia.state.watch("profile", load)
load(app.profile())
