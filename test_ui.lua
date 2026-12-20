-- Run from project root with Lua 5.4+. Exercise the real entry callbacks in separate VMs.
local files, state, watchers, current = {}, {}, {}, {}
local pending, images, trees, visible = {}, {}, {}, false
local props, tips = {}, {}
local interval
local ctx = {
    pluginDir=function() return 'plugin' end, pluginDataDir=function() return '/test' end,
    readFile=function(path) return files[path] end,
    writeFile=function(path,value) files[path]=value; return true end,
    renameFile=function(src,dst) files[dst]=files[src]; files[src]=nil; return true end,
    fileInfo=function() return {size=123,mtime=1} end,
    getSetting=function(k) return ({['bar.default.thickness']=35,['bar.default.position']='bottom',['accessibility.ui_scale']=1.2})[k] end,
    appIconPath=function(name) return name..'.svg' end, focusedOutputName=function() return 'HDMI' end,
    state={get=function(k) return state[k] end,
        set=function(k,v) state[k]=v; for _,fn in ipairs(watchers[k] or {}) do fn(v) end end,
        watch=function(k,fn) watchers[k]=watchers[k] or {}; table.insert(watchers[k],fn) end},
    layer={show=function(id) assert(id=='sheet'); visible=true end, hide=function(id) assert(id=='sheet'); visible=false end,
        configure=function(_,patch) for k,v in pairs(patch) do props[k]=v end end},
    log=function() end, setUpdateInterval=function(ms) interval=ms end,
    runAsync=function(args,fn) assert(type(args)=='table'); table.insert(pending,{args=args,done=fn}); return true end,
    json={encode=function(v) return v end, decode=function(v) return v end},
}
local function entry(file,output)
    local env=setmetatable({noctalia=ctx,barWidget={
        outputName=function() return output end,
        setText=function(s) assert(s=='') end,
        setTooltip=function(t) tips[output]=t end,
        setImage=function(s) images[output]=s end,
        setGlyph=function(s) images[output]=s end,
    },layer={outputName=function() return output end,render=function(t) trees[output]=t end},
    ui=setmetatable({}, {__index=function(_,k) return function(p,children)
        p.kind=k; p.children=children or {}; return p
    end end})},{__index=_G})
    env.require=function(module) return assert(loadfile('plugin/'..module,'t',env))() end
    local load, reason=loadfile('plugin/'..file..'.luau','t',env)
    assert(load,reason); load(); return env
end
local a,b=entry('widget','DP'),entry('widget','HDMI')
assert(images.DP=='blender.svg' and images.HDMI=='blender.svg')
a.onScroll('horizontal',1,true); assert(images.DP=='blender.svg')
a.onScroll('vertical',1,true); assert(images.DP=='noctalia.svg' and images.HDMI=='noctalia.svg')
a.onScroll('vertical',1,false); assert(images.DP=='noctalia.svg' and not visible)
b.onScroll('vertical',-1,true); assert(images.DP=='blender.svg')
assert(#pending==0, 'No subprocess on a simple scroll')
a.onClick(); assert(visible and props.output=='DP' and props.keyboard=='none')
assert(tips.DP==nil and tips.HDMI, 'hide tooltip only on the pinned monitor')
b.onClick(); assert(visible and props.output=='HDMI')
assert(tips.DP and tips.HDMI==nil)
b.onClick(); assert(not visible and tips.HDMI)
a.onClick(); assert(visible and props.output=='DP')
print('PASS: icon, gesture burst, two bars, toggle, no keyboard grab or background fetch')

local sheet=entry('sheet','DP')
local function find(pred,node)
    node=node or trees.DP
    if pred(node) then return node end
    for _,child in ipairs(node.children) do
        local found=find(pred,child); if found then return found end
    end
end
local function text(s) return find(function(n) return n.text==s end) end
local function control(k) return assert(find(function(n) return n.key==k end),'missing control '..k) end
local function send(request,rows)
    request.done({exitCode=0,stdout={rows=rows,source='test'}})
end
local bl={{id='cut',title='Петлевой разрез',group='Mesh',hint='Loop Cut and Slide',index='петлевойразрез/mesh/loopcutandslide|ctrlr|',keys={'Ctrl+R'},rank=1},
          {id='dup',title='Дублировать',group='Object Mode',index='дублировать/objectmode|shiftd|',keys={'Shift+D'},custom=true}}
local sys={{id='clip',title='Буфер обмена',group='Noctalia',index='буферобмена/noctalia|superv|',keys={'Super+V'},rank=1}}
assert(pending[1] and pending[1].args[1]=='/usr/bin/python3')
a.onRightClick(); assert(visible and images.DP=='noctalia.svg')
send(pending[2],sys); send(pending[1],bl)
assert(text('Буфер обмена') and not text('Петлевой разрез'), 'old async result replaced active profile')
a.onScroll('vertical',-1,true); send(pending[3],bl)
assert(text('Петлевой разрез') and not text('Дублировать'))
control('browse').onClick(); assert(props.keyboard=='on_demand')
assert(text('Петлевой разрез') and text('Дублировать'))
local search=control('search').onChange
search('петл'); assert(text('Петлевой разрез') and not text('Дублировать'))
search('CTRL R'); assert(text('Петлевой разрез') and not text('Дублировать'))
search('loop cut'); assert(text('Петлевой разрез') and not text('Дублировать'))
search('дуб'); assert(text('Дублировать') and not text('Петлевой разрез'))
control('star-dup').onClick(); control('back').onClick()
assert(props.keyboard=='none' and text('Дублировать'))
control('star-cut').onClick(); assert(not text('Петлевой разрез') and text('Дублировать'))
a.onRightClick(); send(pending[#pending],sys)
assert(text('Буфер обмена') and not text('Дублировать'))
a.onRightClick(); bl[2].keys={'F8'}; send(pending[#pending],bl)
assert(not text('Петлевой разрез') and text('Дублировать') and text('F8'), 'favorite must follow its command')
control('star-dup').onClick(); assert(not text('Дублировать'))
control('close').onClick(); assert(not visible)
local saved = {rows=bl, source='test', watch='/test/userpref.blend'}
watchers={};state={};a=entry('widget','DP');a.onClick();sheet=entry('sheet','DP')
pending[#pending].done({exitCode=0, stdout=saved})
assert(not text('Дублировать') and not text('Петлевой разрез'), 'empty favorites survived restart')
control('browse').onClick(); control('refresh').onClick();pending[#pending].done({exitCode=-1,timedOut=true})
assert(text('Дублировать'), 'retain last data on refresh error')
assert(find(function(n) return n.text and n.text:find('Не удалось') end), 'no warning on refresh error')
local function retryBlender(reason)
    local n = #pending
    sheet.update()
    assert(#pending==n+1 and pending[n+1].args[6]=='force', 'expected Blender retry after '..reason)
    return pending[n+1]
end
retryBlender('refresh failure').done({exitCode=0, stdout={rows=bl, watch=saved.watch, warning='stale'}})
retryBlender('stale cache').done({exitCode=0, stdout={rows=bl, warning='reference'}})
retryBlender('reference response').done({exitCode=0, stdout=saved})
local count = #pending
sheet.update()
assert(#pending==count and interval==15000, 'only retry unhealthy Blender data on the 15 s update')
a.onRightClick(); assert(props.keyboard=='none' and images.DP=='noctalia.svg')
print('PASS: overlay, search, stale response, per-profile favorites, rebind, empty restart, refresh retry')
