"""Exercise the packaged Miliastra language server on each release platform."""
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import zipfile


def read_messages(stream, messages):
    try:
        while True:
            headers = {}
            for line in iter(stream.readline, b""):
                if not line.strip():
                    break
                key, value = line.split(b":", 1)
                headers[key.lower()] = value.strip()
            if not headers:
                return
            messages.put(json.loads(stream.read(int(headers[b"content-length"]))))
    finally:
        messages.put(None)


def position(text, token, offset=0):
    prefix = text[:text.index(token) + offset]
    return {"line": prefix.count("\n"), "character": len(prefix.rsplit("\n", 1)[-1].encode("utf-16-le")) // 2}


def apply_edits(text, edits):
    """Apply non-overlapping LSP edits in UTF-16 units, as the editor would."""
    def offset(pos):
        lines = text.splitlines(keepends=True)
        return len("".join(lines[:pos["line"]]).encode("utf-16-le")) + pos["character"] * 2

    data = text.encode("utf-16-le")
    limit = len(data)
    for edit in sorted(edits, key=lambda e: offset(e["range"]["start"]), reverse=True):
        begin, end = (offset(edit["range"][key]) for key in ("start", "end"))
        assert 0 <= begin <= end <= limit, edits
        data = data[:begin] + edit["newText"].encode("utf-16-le") + data[end:]
        limit = begin
    return data.decode("utf-16-le")


def check_rename(workspace, send, request):
    doc = {"uri": (workspace / "rename.lua").as_uri()}
    template = """type Record = { ["KEY"]: number, label: string }
local t: Record = { [ [=[KEY]=] ] = 1, label = "id" }
print("中文🎮", t.KEY, t[ [[KEY]] ], t[ [==[
KEY]==] ], t["KEY"], t['KEY'])
local other = { id = 2, ["1st"] = 3, ["goto"] = 4 }
print(other.id)
"""
    source = template.replace("KEY", "id")
    expected = template.replace("KEY", "rowId")
    send("textDocument/didOpen", {"textDocument": dict(doc, languageId="lua", version=1, text=source)})
    for token, offset in [('["id"]', 3), ("[=[id", 4), ("t.id", 3), ("[[id", 3)]:
        changes = request(60, "textDocument/rename", dict(textDocument=doc, position=position(source, token, offset),
                          newName="rowId"))["changes"]
        assert len(changes) == 1, changes
        actual = apply_edits(source, next(iter(changes.values())))
        assert actual == expected, (token, actual)
    for token, offset, name in [('label = "id"', 10, "rowId"), ("t.id", 3, "end"), ("t.id", 3, "goto"),
                                ("t.id", 3, "1st")]:
        request(61, "textDocument/rename", dict(textDocument=doc, position=position(source, token, offset),
                newName=name), expect_error=-32803)
    items = request(62, "textDocument/completion", dict(textDocument=doc, position=position(source, "other.id", 6)))
    for name in ("1st", "goto"):
        item = next(i for i in items if i["label"] == name)
        actual = apply_edits(source, [item["textEdit"], *item["additionalTextEdits"]])
        assert actual == source.replace("other.id", 'other["' + name + '"]'), actual


def check_references(workspace, send, request):
    doc = {"uri": (workspace / "references.lua").as_uri()}
    # Mark exactly the declaration and its uses, leaving shadowed names untouched.
    examples = [
        "local @mask = 8\n@mask |= 3\n@mask <<= 2\ndo local mask = 1; print(mask) end\nreturn @mask",
        "local function f(@value) return @value + 1 end\nprint(f(1))",
        "local function @f() end\n@f()\nreturn @f",
        "local @t = { id = 1 }\nprint(@t.id)\nreturn @t",
        'local t = { @id = 1, value = "id" }\nprint(t.@id, t[@"id"])\nt.@id |= 1',
        "local t = {}\nt.@id = 1\nprint(t.@id)",
        "type @Pair = { x: number }\nlocal p: @Pair = {x=3}\nprint(p)",
        "type @State = string\nlocal x: @State = 'x'\ndo type State = number; local y: State = 1 end",
        "type State = string\nlocal x: State = 'x'\ndo type @State = number; local y: @State = 1 end",
        "type @T = string\nlocal function f<T>(v: T): T return v end\nlocal x: @T = 'x'",
        "local function f<@T>(v: @T): @T return v end\nprint(f(1))",
        "function @OnStart() end\n@OnStart()",
        "@score = 1\nprint(@score)",
    ]
    for version, example in enumerate(examples, 1):
        source = example.replace("@", "")
        starts = []
        for line, content in enumerate(example.splitlines()):
            column = 0
            for char in content:
                if char == "@":
                    starts.append((line, column))
                else:
                    column += 1
        if version == 1:
            send("textDocument/didOpen", {"textDocument": dict(doc, languageId="lua", version=version, text=source)})
        else:
            send("textDocument/didChange", {"textDocument": dict(doc, version=version), "contentChanges": [{"text": source}]})
        for line, column in (starts[0], starts[-1]):
            for include in (True, False):
                refs = request(63, "textDocument/references", dict(textDocument=doc,
                               position={"line": line, "character": column}, context={"includeDeclaration": include}))
                actual = sorted((r["range"]["start"]["line"], r["range"]["start"]["character"]) for r in refs or [])
                assert actual == (starts if include else starts[1:]), (example, line, column, include, actual)

    # A property defined in a closed module still participates in references and rename.
    module = workspace / "scripts" / "settings.lua"
    exported = "--!strict\nlocal t = { [ [=[power]=] ] = 1 }\nprint(t.power)\nreturn t\n"
    module.write_text(exported, encoding="utf-8")
    send("workspace/didChangeWatchedFiles", {"changes": [{"uri": module.as_uri(), "type": 1}]})
    source = '--!strict\nlocal t = require("settings")\nprint("🎮", t.power, t["power"])\n'
    send("textDocument/didChange", {"textDocument": dict(doc, version=len(examples) + 1), "contentChanges": [{"text": source}]})
    cursor = dict(textDocument=doc, position=position(source, "t.power", 3))
    for include in (True, False):
        refs = request(64, "textDocument/references", dict(cursor, context={"includeDeclaration": include}))
        assert len(refs) == (4 if include else 3), refs
        assert sum(r["uri"].endswith("/settings.lua") for r in refs) == (2 if include else 1), refs
    changes = request(65, "textDocument/rename", dict(cursor, newName="speed"))["changes"]
    assert len(changes) == 2, changes
    for uri, edits in changes.items():
        before = exported if uri.endswith("/settings.lua") else source
        assert apply_edits(before, edits) == before.replace("power", "speed"), changes

    exported = "export type Point = { x: number }\nlocal p: Point = {x=0}\nreturn p\n"
    module.write_text(exported, encoding="utf-8")
    send("workspace/didChangeWatchedFiles", {"changes": [{"uri": module.as_uri(), "type": 2}]})
    source = """--!strict
local A = require("settings")
local B = require("settings")
local a: A.Point = A
local b: B.Point = B
local function show(v: ClientUIBaseControl, n: number) v:SetVisible(n > 0) end
print(a, b, show)
"""
    send("textDocument/didChange", {"textDocument": dict(doc, version=len(examples) + 2), "contentChanges": [{"text": source}]})
    for token in ("A.Point", "B.Point"):
        changes = request(69, "textDocument/rename", dict(textDocument=doc, position=position(source, token, 4),
                          newName="Offset"))["changes"]
        assert len(changes) == 2, changes
        for uri, edits in changes.items():
            before = exported if uri.endswith("/settings.lua") else source
            assert apply_edits(before, edits) == before.replace("Point", "Offset"), changes
    for token in ("ClientUIBaseControl", "number"):
        request(70, "textDocument/rename", dict(textDocument=doc, position=position(source, token, 2),
                newName="Changed"), expect_error=-32803)

    # An alias in a narrower scope can refer to a different module exporting the same name.
    other = module.with_name("other.lua")
    other.write_text("export type Point = { y: string }\nreturn {y='hi'}\n", encoding="utf-8")
    send("workspace/didChangeWatchedFiles", {"changes": [{"uri": other.as_uri(), "type": 1}]})
    source = """--!strict
local A = require("settings")
local outer: A.Point = A
do
    local A = require("other")
    local inner: A.Point = A
    print(inner)
end
print(outer)
"""
    send("textDocument/didChange", {"textDocument": dict(doc, version=len(examples) + 3), "contentChanges": [{"text": source}]})
    for variable, target in (("outer", "settings.lua"), ("inner", "other.lua")):
        prefix = variable + ": A."
        cursor = dict(textDocument=doc, position=position(source, prefix, len(prefix) + 1))
        definitions = request(71, "textDocument/definition", cursor)
        assert len(definitions) == 1 and definitions[0]["uri"].endswith("/" + target), definitions
        changes = request(72, "textDocument/rename", dict(cursor, newName="Offset"))["changes"]
        assert len(changes) == 2 and any(uri.endswith("/" + target) for uri in changes), changes
        local = next(edits for uri, edits in changes.items() if uri.endswith("/references.lua"))
        assert apply_edits(source, local) == source.replace(prefix + "Point", prefix + "Offset"), changes


def check_hints(workspace, send, request):
    doc = {"uri": (workspace / "hints.lua").as_uri()}
    source = """local function index(id: number) return id end
local function send(value: number, timeout: number) return value << timeout end
local count = 10
local m = { count, 2 }
print("中文🎮", send(7, 9))
m[index(1)] |= index(2)
print(send(
    4,
    5))
"""
    send("textDocument/didOpen", {"textDocument": dict(doc, languageId="lua", version=1, text=source)})

    def hints(start, end):
        result = request(66, "textDocument/inlayHint", dict(textDocument=doc, range={"start": start, "end": end}))
        return [(h["position"], "".join(p["value"] for p in h["label"])) for h in result]

    first, second = position(source, "7"), position(source, "9")
    assert hints(first, first) == []
    assert hints(first, second) == [(first, "value:")]
    assert hints(second, position(source, "m[")) == [(second, "timeout:")]
    assert hints(position(source, "m["), position(source, "print(send")) == [
        (position(source, "index(1)", 6), "id:"), (position(source, "index(2)", 6), "id:")]
    assert hints(position(source, "5"), position(source, "5", 1)) == [(position(source, "5"), "timeout:")]
    types = hints(position(source, "local count"), position(source, "local m"))
    assert types == [(position(source, "local count", 11), ": number")], types


def check_navigation(workspace, send, request):
    doc = {"uri": (workspace / "navigation.lua").as_uri()}
    source = """--!strict
local t = { ["count"] = 2, label = "count" }
local key = "count"
print("中文🎮", t.count, t["count"], t[ [=[count]=] ], t[key])
local panel = require("ui.panel")
print(panel.id, panel['id'])
local control = game.GetClientUIControl(1)
print(control.visible, control["visible"])
control["SetVisible"](control, true)
"""
    send("textDocument/didOpen", {"textDocument": dict(doc, languageId="lua", version=1, text=source)})

    def at(method, token, offset):
        return request(67, "textDocument/" + method, dict(textDocument=doc, position=position(source, token, offset)))

    local = at("definition", "t.count", 3)
    assert len(local) == 1 and local[0]["range"]["start"] == position(source, '"count"'), local
    for token, offset in [('t["count"]', 5), ("[=[count", 5)]:
        assert at("definition", token, offset) == local
        assert "number" in at("hover", token, offset)["contents"]["value"]
    assert "number" in at("hover", '["count"] =', 4)["contents"]["value"]
    assert "string" in at("hover", 'label = "count"', 10)["contents"]["value"]
    assert at("definition", "t[key]", 3)[0]["range"]["start"] == position(source, "key =")
    external = at("definition", "panel.id", 7)
    assert len(external) == 1 and external[0]["uri"].endswith("/ui/panel.lua"), external
    assert at("definition", "panel['id']", 8) == external
    visible = at("hover", '["visible"]', 5)["contents"]["value"]
    assert visible == at("hover", ".visible", 4)["contents"]["value"] and "可见" in visible, visible
    method = at("hover", '["SetVisible"]', 5)["contents"]["value"]
    assert "SetVisible" in method and "仅设置可见性" in method, method
    signature = at("signatureHelp", "control, true", 10)["signatures"][0]
    assert "仅设置可见性" in signature["documentation"]["value"], signature


def check_signatures(workspace, send, request):
    doc = {"uri": (workspace / "signatures.lua").as_uri()}
    cases = [
        ('emit("中文🎮", |2)', 1),
        ('emit("中文🎮"  |, 2)', 0),
        ('emit("中文🎮" --[[ ignored , ]] |, 2)', 0),
        ('emit("中文🎮", -- comment\n |2)', 1),
        ('emit("中文🎮", 2, true, |false)', 2),
        ('emit("中文🎮", 2, |', 2),
        ('t["中文🎮"]("x", |2)', 1),
    ]
    for version, (call, active) in enumerate(cases, 1):
        if call.startswith("emit"):
            declaration = 'local function emit(key: "中文🎮", value: number, ...: boolean) end'
            expected = ['key: "中文🎮"', "value: number", "...: boolean"]
        else:
            declaration = 'local t = { ["中文🎮"] = function(key: string, value: number) end }'
            expected = ["key: string", "value: number"]
        text = declaration + "\n" + call
        cursor = position(text, "|")
        source = text.replace("|", "")
        if version == 1:
            send("textDocument/didOpen", {"textDocument": dict(doc, languageId="lua", version=version, text=source)})
        else:
            send("textDocument/didChange", {"textDocument": dict(doc, version=version), "contentChanges": [{"text": source}]})
        help_info = request(68, "textDocument/signatureHelp", dict(textDocument=doc, position=cursor))
        signature = help_info["signatures"][help_info["activeSignature"]]
        assert help_info["activeParameter"] == signature["activeParameter"] == active, (call, help_info)
        label = signature["label"].encode("utf-16-le")
        spans = [param["label"] for param in signature["parameters"]]
        assert [label[a * 2:b * 2].decode("utf-16-le") for a, b in spans] == expected, (call, signature)


def check(package, root):
    with zipfile.ZipFile(package) as archive:
        binaries = [n for n in archive.namelist() if n.startswith("extension/server/native/")
                    and Path(n).name in ("luau-lsp", "luau-lsp.exe")]
        assert len(binaries) == 1, binaries
        executable = Path(archive.extract(binaries[0], root))
        definitions = archive.extract("extension/server/definitions/miliastra.d.luau", root)
        docs = archive.extract("extension/server/definitions/zh-cn.json", root)
        en_docs = archive.extract("extension/server/definitions/en.json", root)
        defaults = archive.extract("extension/server/default.luaurc", root)
        manifest = json.loads(archive.read("extension/package.json"))
        names = set(archive.namelist())
        assert "extension/" + manifest["main"].removeprefix("./") + ".js" in names
        assert "extension/client/out/locale.js" in names
        assert "extension/package.nls.json" in names
        assert "extension/package.nls.zh-cn.json" in names
        assert "extension/node_modules/vscode-languageclient/package.json" in names
    executable.chmod(0o755)
    workspace = root / "game"
    module = workspace / "scripts" / "ui" / "panel.lua"
    module.parent.mkdir(parents=True)
    module.write_text("return { id = 7 }\n", encoding="utf-8")
    for name, filename in (("widget", "init.lua"), ("palette", "palette.lua")):
        folder = workspace / "scripts" / name
        folder.mkdir()
        (folder / filename).write_text("return { id = 7 }\n", encoding="utf-8")
    script = workspace / "main.lua"
    source = """--!strict
local panel = require("ui.panel")
local mask = 0x1.8p1 << 2
mask |= panel.id & 7
local control = game.GetClientUIControl(mask)
control:SetVisible((mask >> 1) ~= 0)
local easing: Enum.EaseType = Enum.EaseType.Linear
game.Tween(control, {}, 1):SetEase(easing)
function OnInit() end
function OnStart() end
function OnEnable() end
function OnDisable() end
function OnUpdate(dt: number) dt |= 1; control:SetVisible(dt > 0) end
function OnLevelUpdate(dt: number) end
function OnDestroy() end
local panelSlash = require("ui/panel")
assert(panelSlash.id == panel.id)
local signal = game.ServerSignal("check")
signal:AddIntList({1, 2})
signal:AddFloatList({1.5})
signal:AddStringList({"a", "b"})
signal:AddBoolList({true})
signal:AddGuidList({1})
signal:AddEntityList({1})
signal:AddPrefabIdList({1})
signal:AddConfigIdList({1})
signal:AddVector3List({{x = 1, y = 2, z = 3}})
script:RegisterServerSignalHandler("check", function(name: string, params: {any}) print(name, params) end)
script:RegisterCustomVariableChangedHandler(Enum.CustomVariableEntityType.Level, "check",
    function(entity: Enum.CustomVariableEntityType, name: string) print(entity, name) end)
local function onCursor(data: CursorEventData) print(data.dragging) end
local area = script.object :: ClientUICursorEventAreaControl
area:AddCursorEventListener(Enum.CursorEventType.CursorClick, onCursor)
area:RemoveCursorEventListener(Enum.CursorEventType.CursorClick, onCursor)
area:SimulateCursorClick()
local button = script.object :: ClientUIPresetButtonControl
button:AddCursorEventListener(Enum.CursorEventType.CursorClick, onCursor)
button:RemoveCursorEventListener(Enum.CursorEventType.CursorClick, onCursor)
print(control.id)
local actions = {run = function(value: number) return value end, ["run-task"] = function(value: number) return value end}
print("中文", actions.run)
local function identity<T>(value: T): T return value end
local typed = identity<<typeof({enabled = 1 < 2})>>({enabled = true})
assert(typed.enabled)
printerr("check", mask)
local grid = control :: ClientUIGridScrollerControl
grid.itemPrefabIndex = 1
local reference = control :: ClientUIReferenceControl
print(control.prefabIndex, script.scriptMappingId, reference.referencedPrefabIndex)
control:GetScript(script.scriptMappingId)
local function onKey() return true end
control:AddKeyEventListener(Enum.KeyEventType.KeyboardJumpKeyDown, onKey)
control:RemoveKeyEventListener(Enum.KeyEventType.KeyboardJumpKeyDown, onKey)
signal:AddVector3({x = 1, y = 2, z = 3})
local tween = game.Tween(control, {anchoredPositionX = 10}, 1)
tween:Pause()
game.TweenSequence():Pause()
print(math.maxinteger, math.mininteger, math.type(1), math.tointeger("1"), math.ult(1, 2))
print(math.isnan(0), math.isinf(1), math.atan(1, 2))
print(debug.traceback())
print(Enum.KeyboardKeyCode.CraftspersonKey1)
print(Enum.KeyboardKeyCode.None, Enum.ControllerKeyCode.None)
local mode, target = control:GetControllerNavigation(Enum.ControllerNavigationDir.Up)
control:SetControllerNavigation(Enum.ControllerNavigationDir.Up, mode, target)
if target then target:SetVisible(true) end
print(Color.FromRGBA(1, 2, 3), Color.FromRGBA(1, 2, 3, nil), Color.FromRGBA(1, 2, 3, 4))
print(string.rep("a", 2), string.rep("a", 2, ","), ("a"):rep(2, ","))
local a, b, c = 8, 1, 2
print(a<<b+c>>(b), a<<(b+c)>>(b), a<<(1+2)>>(b), a<<math.floor(b)>>(b))
local nested = identity<<{value: typeof((1 + 2) < 4)}>>({value = true})
assert(nested.value)
if mask == 0 then goto ready end
mask += 1
::ready::
return control
"""
    script.write_text(source, encoding="utf-8")
    proc = subprocess.Popen([executable, "lsp", "--stdio", "--definitions=@miliastra=" + definitions,
                             "--documentation=" + docs, "--base-luaurc=" + defaults],
                            cwd=workspace, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    messages = queue.Queue()
    threading.Thread(target=read_messages, args=(proc.stdout, messages), daemon=True).start()

    settings = {"require": {"modulePaths": ["?.lua"]}, "inlayHints": {"parameterNames": "all"}}

    def write(msg):
        body = json.dumps(msg).encode()
        proc.stdin.write(f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
        proc.stdin.flush()

    def send(method, params, request_id=None):
        msg = dict(jsonrpc="2.0", method=method, params=params)
        if request_id is not None:
            msg["id"] = request_id
        write(msg)

    def receive():
        message = messages.get(timeout=20)
        assert message is not None, "Server exited unexpectedly"
        if message.get("method") == "workspace/configuration":
            write(dict(jsonrpc="2.0", id=message["id"], result=[
                settings if item.get("scopeUri") else {"diagnostics": {"enabled": False}}
                for item in message["params"]["items"]]))
        return message

    def request(i, method, params, *, expect_error=None):
        send(method, params, i)
        while True:
            message = receive()
            if message.get("id") == i and "method" not in message:
                if expect_error is not None:
                    assert message.get("error", {}).get("code") == expect_error, message
                    return
                assert "error" not in message, message
                return message["result"]

    def refresh_settings():
        send("workspace/didChangeConfiguration", {"settings": {}})
        while receive().get("method") != "workspace/configuration":
            pass

    doc = {"uri": script.as_uri()}

    def cursor(line, token, offset):
        column = source.splitlines()[line].index(token) + offset
        return dict(textDocument=doc, position=dict(line=line, character=column))

    try:
        request(1, "initialize", dict(processId=os.getpid(), rootUri=workspace.as_uri(),
                                       capabilities={"workspace": {"configuration": True}, "textDocument": {"diagnostic": {},
                                           "completion": {"completionItem": {"snippetSupport": True}}}}))
        send("initialized", {})
        while receive().get("method") != "workspace/configuration":
            pass
        send("textDocument/didOpen", {"textDocument": dict(doc, languageId="lua", version=1, text=source)})
        missing = request(20, "textDocument/diagnostic", dict(textDocument=doc))["items"]
        assert any("Unknown require" in e["message"] for e in missing), missing
        colon = cursor(5, "control:", len("control:"))
        dot = cursor(source.splitlines().index("print(control.id)"), "control.", len("control."))
        items = request(25, "textDocument/completion", colon)
        assert any(i["label"] == "SetVisible" and i.get("labelDetails") for i in items), items
        items = request(26, "textDocument/completion", dot)
        assert any(i["label"] == "id" for i in items) and not any(i["label"] == "SetVisible" for i in items), items
        settings["require"]["modulePaths"] = ["scripts/?.lua", "scripts/?/init.lua", "scripts/?/?.lua"]
        settings["completion"] = {"showParams": False, "alwaysShowMethods": True}
        refresh_settings()
        diagnostics = request(2, "textDocument/diagnostic", dict(textDocument=doc))
        assert not diagnostics["items"], diagnostics
        module.unlink()
        send("workspace/didChangeWatchedFiles", {"changes": [{"uri": module.as_uri(), "type": 3}]})
        missing = request(30, "textDocument/diagnostic", dict(textDocument=doc))["items"]
        assert any("Unknown require" in e["message"] for e in missing), missing
        module.write_text("return { id = 7 }\n", encoding="utf-8")
        send("workspace/didChangeWatchedFiles", {"changes": [{"uri": module.as_uri(), "type": 1}]})
        restored = request(31, "textDocument/diagnostic", dict(textDocument=doc))
        assert not restored["items"], restored
        for line, name in ((1, "ui.panel"), (15, "ui/panel")):
            items = request(43, "textDocument/completion", cursor(line, name, 3))
            path_range = {"start": cursor(line, name, 0)["position"], "end": cursor(line, name, len(name))["position"]}
            assert any(i.get("textEdit") == {"range": path_range, "newText": name} for i in items), (name, items)
        # VS Code filters the last component. Keep the file's spelling and replace the whole path.
        module.with_name("notes.md").write_text("Notes", encoding="utf-8")
        module.with_name("user's.lua").write_text("return 1", encoding="utf-8")
        paths = {"uri": (workspace / "paths.lua").as_uri()}
        examples = [
            ('print("🎮", require("', 'ui.P|', '"))', 'ui.panel'),
            ("require('", 'ui/P|', "')", 'ui/panel'),
            ('require("', 'ui.PnL|', '")', 'ui.panel'),
            ('require([=[', 'ui.p|.old', ']=])', 'ui.panel'),
            ('require([[', 'ui.u|', ']])', "ui.user's"),
            ('require("', './scripts/ui/|', '")', './scripts/ui/panel'),
        ]
        send("textDocument/didOpen", {"textDocument": dict(paths, languageId="lua", version=1,
             text="\n".join(left + path.replace("|", "") + right for left, path, right, _ in examples))})
        path_requests = []
        for line, (left, path, _, expected) in enumerate(examples):
            start = len(left.encode("utf-16-le")) // 2
            pos = {"line": line, "character": start + path.index("|")}
            params = dict(textDocument=paths, position=pos)
            path_requests.append(params)
            edits = [item.get("textEdit") for item in request(50, "textDocument/completion", params)]
            span = {"start": dict(pos, character=start), "end": dict(pos, character=start + len(path) - 1)}
            assert {"range": span, "newText": expected} in edits, (path, edits)
            assert not any(edit and "notes" in edit["newText"] for edit in edits), edits
            if path == "ui.PnL|":
                assert not any(edit and "user" in edit["newText"] for edit in edits), edits
        settings["ignoreGlobs"] = ["scripts/ui/**"]
        refresh_settings()
        for params in path_requests:
            items = request(51, "textDocument/completion", params)
            assert not any("panel" in item["label"] for item in items), items
        assert not request(52, "textDocument/diagnostic", dict(textDocument=doc))["items"]
        settings["ignoreGlobs"] = []
        refresh_settings()
        assert any(i["label"] == "panel" for i in request(53, "textDocument/completion", cursor(1, "ui.panel", 3)))
        # A directory backed by a module template must be offered as a file, not just a folder.
        packages = {"uri": (workspace / "packages.lua").as_uri()}
        send("textDocument/didOpen", {"textDocument": dict(packages, languageId="lua", version=1,
             text='--!strict\nreturn require("widget").id + require("palette").id')})
        assert not request(58, "textDocument/diagnostic", dict(textDocument=packages))["items"]
        items = request(59, "textDocument/completion", dict(textDocument=packages,
                        position={"line": 1, "character": len('return require("')}))
        assert {"widget", "palette"} <= {item["label"] for item in items if item["kind"] == 17}, items
        partial = {"uri": (workspace / "typing.lua").as_uri()}
        typing = 'return require("ui.'
        send("textDocument/didOpen", {"textDocument": dict(partial, languageId="lua", version=1, text=typing)})
        pos = {"line": 0, "character": len(typing)}
        items = request(55, "textDocument/completion", dict(textDocument=partial, position=pos))
        assert any(item.get("textEdit") == {"newText": "ui.panel", "range": {
            "start": dict(pos, character=typing.index("ui.")), "end": pos}} for item in items), items
        assert request(56, "textDocument/diagnostic", dict(textDocument=partial))["items"]
        send("textDocument/didChange", {"textDocument": dict(partial, version=2),
             "contentChanges": [{"text": "local require = function(x) return x end\n" + typing}]})
        items = request(57, "textDocument/completion", dict(textDocument=partial, position=dict(pos, line=1)))
        assert not any(item["label"] == "panel" for item in items), items
        edits = request(45, "textDocument/rename", dict(cursor(2, "mask", 1), newName="flags"))["changes"]
        assignments = [e for group in edits.values() for e in group if e["range"]["start"]["line"] == 3]
        assert assignments == [{"range": {"start": {"line": 3, "character": 0},
                                          "end": {"line": 3, "character": 4}}, "newText": "flags"}], assignments
        result = request(3, "textDocument/completion", cursor(5, "control:", len("control:")))
        items = result if isinstance(result, list) else result["items"]
        assert any(item["label"] == "SetVisible" for item in items)
        assert not any(i.get("labelDetails") or i["label"] == "id" for i in items), items
        items = request(27, "textDocument/completion", dot)
        method = next(i for i in items if i["label"] == "SetVisible")
        assert not method.get("labelDetails") and method["insertText"] == "SetVisible(${1:visible})$0", method
        assert method["additionalTextEdits"] == [{"newText": ":", "range": {
            "start": dict(dot["position"], character=dot["position"]["character"] - 1), "end": dot["position"]}}], method
        action_line = source.splitlines().index('print("中文", actions.run)')
        action_cursor = cursor(action_line, "actions.", len("actions."))
        items = request(29, "textDocument/completion", action_cursor)
        action = next(i for i in items if i["label"] == "run-task")
        assert action["textEdit"]["newText"] == '["run-task"](${1:value})$0', action
        assert action["additionalTextEdits"] == [{"newText": "", "range": {
            "start": dict(action_cursor["position"], character=action_cursor["position"]["character"] - 1),
            "end": action_cursor["position"]}}], action
        # A property key is a Lua string literal inside a snippet only when parentheses are enabled.
        keys = {"uri": (workspace / "keys.lua").as_uri()}
        key = 'a"b\\c$1'
        literal = "[" + json.dumps(key) + "]"
        keyed = "local t = {run = 1, " + literal + " = function(x: number) return x end}\nreturn t.run"
        send("textDocument/didOpen", {"textDocument": dict(keys, languageId="lua", version=1, text=keyed)})
        for version, parentheses in enumerate((True, False), 2):
            settings["completion"]["addParentheses"] = parentheses
            refresh_settings()
            send("textDocument/didChange", {"textDocument": dict(keys, version=version),
                 "contentChanges": [{"text": keyed + "\n" * version}]})
            items = request(54, "textDocument/completion", dict(textDocument=keys, position={"line": 1, "character": 10}))
            item = next(i for i in items if i["label"] == key)
            expected = literal.replace("\\", "\\\\").replace("$", "\\$") + "(${1:x})$0" if parentheses else literal
            assert item["textEdit"] == {"newText": expected, "range": {
                "start": {"line": 1, "character": 9}, "end": {"line": 1, "character": 12}}}, item
            assert item.get("insertTextFormat", 1) == (2 if parentheses else 1), item
        settings["completion"].pop("addParentheses")
        refresh_settings()
        items = request(28, "textDocument/completion", cursor(4, "game.", len("game.")))
        assert any(i["label"] == "GetClientUIControl" for i in items), items
        result = request(4, "textDocument/definition", cursor(3, "panel.id", 7))
        assert any(loc["uri"].endswith("/ui/panel.lua") and loc["range"]["start"] == {"line": 0, "character": 9}
                   for loc in result), result
        hover = request(5, "textDocument/hover", cursor(5, "SetVisible", 3))
        assert "仅设置可见性" in hover["contents"]["value"], hover
        key_line = source.splitlines().index("print(Enum.KeyboardKeyCode.CraftspersonKey1)")
        hover = request(40, "textDocument/hover", cursor(key_line, "CraftspersonKey1", 3))
        assert "默认物理键：1" in hover["contents"]["value"], hover
        event_line = next(i for i, line in enumerate(source.splitlines()) if "Enum.KeyEventType." in line)
        items = request(48, "textDocument/completion", cursor(event_line, "Enum.KeyEventType.", len("Enum.KeyEventType.")))
        events = {item["label"] for item in items}
        assert {"KeyboardJumpKeyDown", "ControllerMenuConfirmKeyUp"} <= events, events
        assert events.isdisjoint({"KeyboardNoneDown", "KeyboardNoneUp", "ControllerNoneDown", "ControllerNoneUp"}), events
        color_line = next(i for i, line in enumerate(source.splitlines()) if "Color.FromRGBA" in line)
        hover = request(49, "textDocument/hover", cursor(color_line, "FromRGBA", 2))
        assert "默认" in hover["contents"]["value"] and "255" in hover["contents"]["value"], hover
        math_line = next(i for i, line in enumerate(source.splitlines()) if "math.maxinteger" in line)
        items = request(41, "textDocument/completion", cursor(math_line, "math.", len("math.")))
        names = {item["label"] for item in items}
        assert {"maxinteger", "mininteger", "type", "tointeger", "ult", "isnan", "isinf"} <= names, names
        assert "clamp" not in names, names
        debug_line = source.splitlines().index("print(debug.traceback())")
        items = request(42, "textDocument/completion", cursor(debug_line, "debug.", len("debug.")))
        assert {item["label"] for item in items} == {"traceback"}, items
        signature = request(21, "textDocument/signatureHelp", cursor(5, "mask", 2))
        assert signature and "SetVisible" in signature["signatures"][0]["label"], signature
        hints = request(22, "textDocument/inlayHint", dict(textDocument=doc,
                        range={"start": {"line": 2, "character": 0}, "end": {"line": 13, "character": 0}}))
        assert hints and not any("disp:" in json.dumps(h) or '"x:"' in json.dumps(h)
                                 for h in hints if h["position"]["line"] in (2, 3, 5, 12)), hints
        tokens = request(23, "textDocument/semanticTokens/full", dict(textDocument=doc))["data"]
        line = column = 0
        previous_end = (0, 0)
        for i in range(0, len(tokens), 5):
            delta_line, delta_column, length = tokens[i:i + 3]
            line += delta_line
            column = delta_column if delta_line else column + delta_column
            assert (line, column) >= previous_end and length > 0, tokens
            previous_end = (line, column + length)
        send("textDocument/didChange", {"textDocument": dict(doc, version=2),
             "contentChanges": [{"text": source.replace("GetClientUIControl(mask)", 'GetClientUIControl("bad")')
                                .replace("function OnInit()", "local function OnInit()")
                                .replace("function OnStart()", "function OnCustom()")
                                .replace("control:SetVisible(dt > 0)", 'control:SetVisible("bad")')
                                .replace("AddIntList({1, 2})", "AddIntList(1)")
                                .replace("area:SimulateCursorClick()", "local event = area:SimulateCursorClick(); print(event.dragging)")
                                .replace("grid.itemPrefabIndex = 1", "grid.itemPrefabId = 1")
                                .replace("local function onKey() return true end", "local function onKey() return 'bad' end")
                                .replace("signal:AddVector3({x = 1, y = 2, z = 3})", "signal:AddVector3({x = 'bad', y = false})")
                                .replace("tween:Pause()", "tween:Pause():Resume()")
                                .replace("game.TweenSequence():Pause()", "game.TweenSequence():Pause():Resume()")
                                .replace("print(debug.traceback())", "coroutine.create(function() end); print(debug.info(1, 'n'))")
                                .replace("print(Enum.KeyboardKeyCode.CraftspersonKey1)", 'control.active = true; control["visible"] = false; control.id += 1')
                                .replace("if target then target:SetVisible(true) end", "target:SetVisible(true)")
                                .replace('string.rep("a", 2, ",")', 'string.rep("a", 2, false)')
                                .replace("return control", 'local unusedValue = 1\nlocal unusedImport = require("ui.panel")\nreturn control')}]})
        errors = request(6, "textDocument/diagnostic", dict(textDocument=doc))["items"]
        assert any(e["range"]["start"]["line"] == 4 and "number" in e["message"] for e in errors), errors
        assert not any(e["code"] == 8 for e in errors), errors
        assert not any(e["code"] == 7 for e in errors) and any(e["code"] == 9 for e in errors), errors
        assert any(e["range"]["start"]["line"] == 12 and "boolean" in e["message"] for e in errors), errors
        assert any("{number}" in e["message"] for e in errors), errors
        click_line = source.splitlines().index("area:SimulateCursorClick()")
        assert any(e["range"]["start"]["line"] == click_line and e["severity"] == 1 for e in errors), errors
        error_lines = {e["range"]["start"]["line"] for e in errors if e["severity"] == 1}
        for original in ("grid.itemPrefabIndex = 1",
                         "control:AddKeyEventListener(Enum.KeyEventType.KeyboardJumpKeyDown, onKey)",
                         "signal:AddVector3({x = 1, y = 2, z = 3})", "tween:Pause()",
                         "game.TweenSequence():Pause()", "print(debug.traceback())",
                         "print(Enum.KeyboardKeyCode.CraftspersonKey1)"):
            assert source.splitlines().index(original) in error_lines, (original, errors)
        readonly = [e for e in errors if e["range"]["start"]["line"] == key_line]
        assert len(readonly) == 3 and all("read-only" in e["message"] for e in readonly), readonly
        for prefix in ("if target then", "print(string.rep"):
            assert next(i for i, line in enumerate(source.splitlines()) if line.startswith(prefix)) in error_lines, errors
        ordinary = {"uri": (workspace / "ordinary.lua").as_uri()}
        ordinary_source = """local state = {ui = {}}
local function refresh() state.ui.title.text = "ready" end
state.ui.title = game.GetClientUIControl(1)
refresh()
printerr(math.maxinteger)
local unusedValue = 1
local unusedImport = require("ui.panel")
local control = game.GetClientUIControl(1)
control:SetVisible(true)
assert(string.match("{1:ps.A}", "^%{1:[%a]+%."))
assert(string.match("{", "[%{%}]"))
"""
        send("textDocument/didOpen", {"textDocument": dict(ordinary, languageId="lua", version=1, text=ordinary_source)})
        default_errors = request(33, "textDocument/diagnostic", dict(textDocument=ordinary))["items"]
        assert {e["code"] for e in default_errors} == {9}, default_errors
        items = request(34, "textDocument/completion", dict(textDocument=ordinary, position={"line": 8, "character": 8}))
        assert any(i["label"] == "SetVisible" for i in items), items
        hover = request(35, "textDocument/hover", dict(textDocument=ordinary, position={"line": 8, "character": 11}))
        assert "仅设置可见性" in hover["contents"]["value"], hover
        send("textDocument/didChange", {"textDocument": dict(ordinary, version=2),
             "contentChanges": [{"text": ordinary_source + 'print(string.match("x", "%"))\ngoto missingLabel\nlocal broken = )\n'}]})
        syntax_errors = request(36, "textDocument/diagnostic", dict(textDocument=ordinary))["items"]
        parse_errors = [e for e in syntax_errors if e["message"].startswith("SyntaxError:")]
        assert any(e["range"]["start"]["line"] == len(ordinary_source.splitlines()) + 2 for e in parse_errors), parse_errors
        assert any("missingLabel" in e["message"] for e in parse_errors), parse_errors
        assert any(e["code"] == 18 for e in syntax_errors), syntax_errors
        override = {"uri": (workspace / "override.lua").as_uri()}
        send("textDocument/didOpen", {"textDocument": dict(override, languageId="lua", version=1,
             text='local function OnInit() end\nfunction OnCustom() end\nfunction OnStart() end\ngame.GetClientUIControl("bad")')})
        assert not request(46, "textDocument/diagnostic", dict(textDocument=override))["items"]
        config = workspace / ".luaurc"
        config.write_text('{"languageMode": "strict", "lint": {"FunctionUnused": true}}', encoding="utf-8")
        send("workspace/didChangeWatchedFiles", {"changes": [{"uri": config.as_uri(), "type": 1}]})
        overridden = request(32, "textDocument/diagnostic", dict(textDocument=override))["items"]
        unused = [e["message"] for e in overridden if e["code"] == 8]
        assert len(unused) == 2 and any("'OnInit'" in m for m in unused) and any("'OnCustom'" in m for m in unused), overridden
        assert any(e["range"]["start"]["line"] == 3 and "number" in e["message"] for e in overridden), overridden
        config.unlink()
        send("workspace/didChangeWatchedFiles", {"changes": [{"uri": config.as_uri(), "type": 3}]})
        assert not request(47, "textDocument/diagnostic", dict(textDocument=override))["items"]
        no_import = {"uri": (workspace / "no-import.lua").as_uri()}
        send("textDocument/didOpen", {"textDocument": dict(no_import, languageId="lua", version=1,
             text='--!strict\nprint(panel)\n')})
        items = request(37, "textDocument/completion", dict(textDocument=no_import, position={"line": 1, "character": 11}))
        assert not any(i["label"] == "panel" and i.get("additionalTextEdits") for i in items), items
        actions = request(38, "textDocument/codeAction", dict(textDocument=no_import,
            range={"start": {"line": 1, "character": 6}, "end": {"line": 1, "character": 11}},
            context={"diagnostics": []}))
        assert not any(a["title"].startswith("Add require") or a["title"] == "Add all missing requires" for a in actions), actions
        outside = {"uri": (root / "game-other" / "main.lua").as_uri()}
        send("textDocument/didOpen", {"textDocument": dict(outside, languageId="lua", version=1,
             text='--!strict\nlocal value: number = "bad"\nreturn value')})
        outside_errors = request(24, "textDocument/diagnostic", dict(textDocument=outside))["items"]
        assert not outside_errors, outside_errors  # A sibling folder must use the global configuration.
        check_rename(workspace, send, request)
        check_references(workspace, send, request)
        settings["inlayHints"].update(variableTypes=True, functionReturnTypes=True, parameterTypes=True)
        refresh_settings()
        check_hints(workspace, send, request)
        check_navigation(workspace, send, request)
        check_signatures(workspace, send, request)
        request(7, "shutdown", None)
        send("exit", None)
        assert proc.wait(timeout=5) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        proc.stdin.close()
        proc.stdout.close()
    check_english_hover(executable, definitions, en_docs, defaults, workspace)


def check_english_hover(executable, definitions, en_docs, defaults, workspace):
    proc = subprocess.Popen([executable, "lsp", "--stdio", "--definitions=@miliastra=" + definitions,
                             "--documentation=" + en_docs, "--base-luaurc=" + defaults],
                            cwd=workspace, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    messages = queue.Queue()
    threading.Thread(target=read_messages, args=(proc.stdout, messages), daemon=True).start()

    def send(method, params, request_id=None):
        msg = dict(jsonrpc="2.0", method=method, params=params)
        if request_id is not None:
            msg["id"] = request_id
        body = json.dumps(msg).encode()
        proc.stdin.write(f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
        proc.stdin.flush()

    def request(i, method, params):
        send(method, params, i)
        while True:
            message = messages.get(timeout=20)
            assert message is not None, "English doc server exited unexpectedly"
            if message.get("method") == "workspace/configuration":
                reply = json.dumps(dict(jsonrpc="2.0", id=message["id"], result=[
                    {"diagnostics": {"enabled": True}} for _ in message["params"]["items"]])).encode()
                proc.stdin.write(f"Content-Length: {len(reply)}\r\n\r\n".encode() + reply)
                proc.stdin.flush()
            elif message.get("id") == i and "method" not in message:
                assert "error" not in message, message
                return message["result"]

    try:
        request(1, "initialize", {"rootUri": workspace.as_uri(), "capabilities": {}})
        send("initialized", {})
        doc = {"uri": (workspace / "english_hover.lua").as_uri()}
        text = "local control = game.GetClientUIControl(1)\ncontrol:SetVisible(true)\nprint(Enum.KeyboardKeyCode.CraftspersonKey1)\nprint(Color.FromRGBA(1, 2, 3))\n"
        send("textDocument/didOpen", {"textDocument": dict(doc, languageId="lua", version=1, text=text)})
        hover_vis = request(2, "textDocument/hover", {"textDocument": doc, "position": position(text, "SetVisible", 3)})
        assert "Sets visibility only" in hover_vis["contents"]["value"], hover_vis
        hover_key = request(3, "textDocument/hover", {"textDocument": doc, "position": position(text, "CraftspersonKey1", 3)})
        assert "Default key: 1" in hover_key["contents"]["value"], hover_key
        hover_color = request(4, "textDocument/hover", {"textDocument": doc, "position": position(text, "FromRGBA", 2)})
        assert "defaulting to 255" in hover_color["contents"]["value"], hover_color
        request(5, "shutdown", None)
        send("exit", None)
        assert proc.wait(timeout=5) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        proc.stdin.close()
        proc.stdout.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        check(sys.argv[1], Path(directory))
    print("Packaged LSP passed: diagnostics, completion, navigation, hover, rename, references, hints and signatures.")
