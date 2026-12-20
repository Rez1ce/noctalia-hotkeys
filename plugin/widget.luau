local app = require("./common.luau")
local profile = app.profile()

local function tooltip(output)
    if output and output == barWidget.outputName() then barWidget.setTooltip(nil); return end
    barWidget.setTooltip({{"Избранные хоткеи", app.titles[profile]}, {"Колесо или ПКМ", "Сменить набор"}})
end

local function paint(name)
    profile = name
    local icon = app.icon(name)
    if icon then barWidget.setImage(icon, false, 19, 19)
    else barWidget.setGlyph(name == "system" and "noctalia" or "brand-blender") end
    tooltip(noctalia.state.get("shown"))
end

local function switch()
    local name = profile == "blender" and "system" or "blender"
    noctalia.state.set("profile", name)
    if not app.save("profile", name) then noctalia.log("Профиль сохранён только до перезапуска") end
end

function onScroll(axis, steps, startsGesture)
    if axis == "vertical" and steps ~= 0 and startsGesture then switch() end
end

function onRightClick() switch() end

function onClick()
    local output = barWidget.outputName() or noctalia.focusedOutputName() or "focused"
    if noctalia.state.get("shown") == output then app.close(); return end
    -- One bar reserves space and the other doesn't. Use the same gap from the physical edge.
    local edge = noctalia.getSetting("bar.default.position") or "bottom"
    local side = (edge == "left" or edge == "right") and "bottom" or "right"
    local offset = (noctalia.getSetting("bar.default.thickness") or 35) + 9
    noctalia.state.set("shown", output)
    noctalia.layer.configure("sheet", {output=output, keyboard="none", anchors={edge, side},
        margins={[edge]=offset, [side]=12}})
    noctalia.layer.show("sheet")
end

function onIpc(event)
    if event == "status" then
        noctalia.log("Hotkeys button: " .. (barWidget.outputName() or "?") .. " " .. profile)
    end
end

noctalia.state.watch("profile", paint)
noctalia.state.watch("shown", tooltip)
barWidget.setText("")
paint(profile)
