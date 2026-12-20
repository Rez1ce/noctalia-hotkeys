local M = {dir=noctalia.pluginDataDir(), titles={blender="Blender", system="Система"}}
local icons = {}

function M.icon(profile)
    local app = profile == "system" and "noctalia" or "blender"
    if icons[app] == nil then icons[app] = noctalia.appIconPath(app, 32) or false end
    return icons[app]
end

function M.read(name)
    if M.dir then return noctalia.readFile(M.dir .. "/" .. name) end
end

function M.save(name, text)
    if not M.dir or not text then return false end
    local path = M.dir .. "/" .. name
    return noctalia.writeFile(path .. ".tmp", text) and noctalia.renameFile(path .. ".tmp", path)
end

function M.profile()
    local name = noctalia.state.get("profile") or M.read("profile")
    return M.titles[name] and name or "blender"
end

function M.close()
    noctalia.state.set("shown", "")
    noctalia.layer.hide("sheet")
end

return M
