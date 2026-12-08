"""C# in `aix code style`, read without a parser (csharplex, csharpunits; Roslyn is the referee of
tests/benchmark/csharpstyle.py). The lexer neutralises what is not code, position by position: every string form
(regular, verbatim, raw, interpolated with its holes kept as code), comments, character literals, preprocessor
lines. The units are methods, constructors, finalisers, operators, accessors with a body, local functions and
expression bodies; a lambda stays in its unit. A brace that opens no block (an initialiser, a `switch` expression, a
property pattern) is no nesting level, the `?` of a nullable type is no branch, `using` and `lock` blocks are no
nesting level for cognitive complexity. Graph, dead code and clones: test_csharpgraph.py."""
import sys, unittest
from pathlib import Path

from helpers import KIT, fixture, install, project_cmd, temp_home

sys.path.insert(0, str(KIT / ".aix" / "scripts"))
import csharplex, csharpunits, modernise, runtime, stylemetrics  # noqa: E402

ORDERS = '''using System;
namespace Shop;

public class Orders : IOrders
{
    private readonly Dictionary<string, int> _stock = new() { ["a"] = 1, ["b"] = 2 };
    public int Count => _stock.Count;

    public int Reserved
    {
        get { return _reserved; }
        private set
        {
            if (value < 0) { throw new ArgumentOutOfRangeException(nameof(value)); }
            _reserved = value;
        }
    }

    /// <summary>Reserves what the stock allows.</summary>
    [HttpPost("reserve")]
    public Order? Reserve(string? sku, int quantity, Dictionary<string, List<int?>>? notes = null)
    {
        if (sku is null || quantity <= 0) return null;
        var order = quantity > 10 ? new Order(sku) { Bulk = true } : new Order(sku);
        foreach (var (key, left) in _stock)
        {
            if (key == sku && left >= quantity)
            {
                Console.WriteLine($"{sku}: {(left > quantity ? "partly" : "all")} {quantity:N0} {{kept}}");
            }
        }
        return order;
    }

    public string Tier(int total) => total switch
    {
        > 1000 => "gold",
        > 100 when Count > 0 => "silver",
        _ => "standard",
    };

    public int Locked(int a)
    {
        lock (_stock)
        {
            using (var scope = Begin())
            {
                if (a > 0) { return a; }
            }
        }
        int Twice(int v) => v * 2;
        return Twice(a);
    }

    private int Forward(int a, int b) => Compute(a, b);

    private void Quiet(int unused)
    {
        var total = Compute(1, 2);
        try { Flush(); }
        catch (Exception) { }
    }

    private void OnChanged(object sender, EventArgs e) { Flush(); }

    public override string ToString() => Tier(Count);

    public static Orders operator +(Orders a, Orders b) => a;

    public int badName() { return 1; }
}

public interface IOrders { Order? Reserve(string? sku, int quantity, Dictionary<string, List<int?>>? notes = null); int Count { get; } }
'''


def by_name(fxs: list) -> dict:
    return {fx["name"]: fx for fx in fxs}


class CsharpLexer(unittest.TestCase):
    def same_shape(self, text: str) -> str:
        masked = csharplex.mask(text)
        self.assertEqual((len(masked), masked.count("\n")), (len(text), text.count("\n")), text)
        return masked

    def test_strings_lose_their_text_and_keep_their_quotes(self):
        self.assertEqual(self.same_shape('a = "x { // y"; // real {'), 'a = "        "; //       ')
        self.assertEqual(self.same_shape('p = @"c:\\dir\\" + @"say ""hi"" {";'), 'p =  "       " +  "            ";')
        self.assertEqual(self.same_shape("c = '{'; d = '\\''; e = '\\u0041';"), "c = ' '; d = '  '; e = '      ';")
        self.assertEqual(self.same_shape('e = ""; f = @""""; g = "}";'), 'e = ""; f =  "  "; g = " ";')

    def test_a_raw_string_ends_at_as_many_quotes_as_it_starts_with(self):
        masked = self.same_shape('r = """\n  { "json": 1 } // no\n  """; x = 1;')
        self.assertNotIn("json", masked)
        self.assertNotIn("{", masked)
        self.assertTrue(masked.startswith('r = ""') and masked.endswith(' ; x = 1;'), "over several lines: `\"\"` where it starts, " + masked)
        self.assertEqual(self.same_shape('s = @"\r\n {\r\n";'), 's = ""\r\n  \r\n ;', "nothing is written over a line end")

    def test_the_holes_of_an_interpolated_string_stay_code(self):
        self.assertEqual(self.same_shape('s = $"a {x} b {y:N2} {{lit}} {(f ? "q" : "r")}";'), 's = ""  (x)   (y   )         ((f ? " " : " ")) ;')
        self.assertEqual(self.same_shape('s = $@"dir\\{name}\\""x""";'), 's = ""     (name)       ;')
        self.assertIn("( value + 1)", self.same_shape('s = $$"""\n {"k": {{value + 1}} }\n """;'), "two `$`: a hole takes two braces, one is text")
        self.assertEqual(self.same_shape('s = $"{items.Select(i => $"[{i}]").Count()}";'), 's = ""(items.Select(i => "" (i)  ).Count()) ;')

    def test_comments_keep_their_marker(self):
        self.assertEqual(self.same_shape("/// <summary>{</summary>\nvoid F() { }"), "///                     \nvoid F() { }")
        self.assertEqual(self.same_shape("/* a { */ x(); /** b\n * } */ y();"), "/*     */ x(); /**  \n     */ y();")

    def test_one_branch_of_a_conditional_is_read(self):
        masked = self.same_shape("#if DEBUG\n a {\n#else\n b {\n#endif\n }\n#region R\n")
        self.assertEqual(masked.split(), ["a", "{", "}"], "the first branch: the braces balance")


class CsharpUnits(unittest.TestCase):
    def analyse(self, text: str = ORDERS, name: str = "/srv/shop/src/Shop/Orders.cs") -> dict:
        self.assertEqual(len(csharpunits.units(text)[0]), len(text), "the shaped text keeps every position")
        return by_name(stylemetrics._csharp_functions(Path(name), text))

    def test_every_kind_of_unit_and_nothing_else(self):
        fxs = self.analyse()
        self.assertEqual(sorted(fxs), sorted(["Orders.Count", "Orders.Reserved.get", "Orders.Reserved.set", "Orders.Reserve", "Orders.Tier", "Orders.Locked", "Orders.Twice",
                                              "Orders.Forward", "Orders.Quiet", "Orders.OnChanged", "Orders.ToString", "Orders.operator +", "Orders.badName"]),
                         "no unit for a field initialiser, an auto-property or an interface member without a body")
        self.assertEqual((fxs["Orders.Reserve"]["line"], fxs["Orders.Reserved.set"]["line"], fxs["Orders.Tier"]["line"]), (21, 12, 35), "the line of the name")

    def test_nullable_types_initialisers_and_holes_are_read_as_what_they_are(self):
        reserve = self.analyse()["Orders.Reserve"]
        self.assertEqual(reserve["params"], 3, "generic arguments and a default value are not parameters")
        self.assertEqual(reserve["cyclomatic"], 8, "if, ||, the ternary, foreach, if, &&, the ternary in the hole: none for `string?`, `Order?`, `int?`")
        self.assertEqual(reserve["nesting"], 2, "`new Order(sku) { Bulk = true }` opens no block")
        self.assertEqual(reserve["cognitive"], 8, "if 1, || 1, ternary 1, foreach 1, if 2, && 1, ternary 1")
        self.assertTrue(reserve["docstring"] and reserve["decorated"] and reserve["public"], "the doc comment is above the attribute")

    def test_expression_bodies_and_switch_expressions(self):
        fxs = self.analyse()
        self.assertEqual((fxs["Orders.Tier"]["cyclomatic"], fxs["Orders.Tier"]["nesting"], fxs["Orders.Tier"]["lines"]), (4, 0, 6), "three arms are three paths, the braces no level")
        self.assertEqual((fxs["Orders.Count"]["lines"], fxs["Orders.Count"]["cyclomatic"]), (1, 1))
        self.assertEqual(fxs["Orders.Reserved.set"]["cyclomatic"], 2)

    def test_using_and_lock_are_no_nesting_level_and_a_local_function_is_its_own_unit(self):
        fxs = self.analyse()
        self.assertEqual(fxs["Orders.Locked"]["cognitive"], 1, "the `if` inside lock and using costs 1, as Campbell counts try")
        self.assertEqual(fxs["Orders.Locked"]["nesting"], 3, "the blocks are still depth")
        self.assertEqual((fxs["Orders.Twice"]["params"], fxs["Orders.Twice"]["public"]), (1, False))

    def test_hygiene_and_pass_through(self):
        fxs = self.analyse()
        self.assertEqual(fxs["Orders.Forward"]["passthrough"], "Compute", "a PascalCase callee is a method in C#, a constructor needs `new`")
        quiet = " ".join(msg for _, msg in fxs["Orders.Quiet"]["hygiene"])
        self.assertIn("variable `total`", quiet)
        self.assertIn("swallowed", quiet)
        self.assertIn("parameter `unused`", quiet, "a private method's parameter nobody reads")
        self.assertEqual(fxs["Orders.OnChanged"]["hygiene"], [], "sender and e: the delegate dictates them")
        self.assertEqual(fxs["Orders.ToString"]["passthrough"], None, "an override is a contract")

    def test_a_test_is_known_by_its_folder_its_file_or_its_attribute(self):
        test = "public class T\n{\n    [Fact]\n    public void Adds_a_line()\n    {\n        Run();\n    }\n}\n"
        self.assertTrue(self.analyse(test, "/srv/shop/tests/Shop.Tests/OrderTests.cs")["T.Adds_a_line"]["test"])
        self.assertTrue(self.analyse(test, "/srv/shop/src/Shop/Checks.cs")["T.Adds_a_line"]["test"], "the attribute")
        self.assertTrue(stylemetrics.is_test(Path("/srv/shop/Shop.Tests/Order.cs"), "Adds"), "the project folder")
        self.assertFalse(self.analyse(test.replace("[Fact]", ""), "/srv/shop/src/Shop/Checks.cs")["T.Adds_a_line"]["test"])

    def test_what_a_brace_opens(self):
        text = ('class C\n{\n    int F(object o)\n    {\n        var a = new[] { 1, 2 };\n        var b = new List<int>(3) { 1 };\n        if (o is string { Length: > 0 } s) { a[0] = s.Length; }\n'
                '        Action g = () => { if (a.Length > 0) { b.Add(1); } };\n        var c = o with { };\n        switch (a.Length) { case 1: { break; } default: break; }\n        return b.Count;\n    }\n}\n')
        f = self.analyse(text)["C.F"]
        self.assertEqual(f["nesting"], 2, "the lambda's block and the `if` in it; the switch statement's braces and the block of its section")
        self.assertEqual(f["cyclomatic"], 4, "if, if, switch")

    def test_shapes_met_in_real_projects(self):
        text = ('\ufeffnamespace N\n{\n    class C\n    {\n        [Obsolete("x", false)]\n        public int? Kind => 1;\n\n        private async Task<(int a, string b)>\n            Find(\n'
                '            [Description("a, b"), Required] string text, [FromBody] int n)\n        {\n            Run(() => { Parse(@"{\n  ""a"": 1 }}}\n"); }, "after");\n            return (1, text);\n\n'
                '            static TimeSpan? Delay(int attempt)\n            {\n                return null;\n            }\n        }\n    }\n}\n')
        fxs = self.analyse(text)
        self.assertEqual(sorted(fxs), ["C.Delay", "C.Find", "C.Kind"], "a byte order mark is no code; a local function may return a nullable type")
        self.assertEqual((fxs["C.Kind"]["params"], fxs["C.Find"]["params"]), (0, 2), "an attribute's parentheses and commas are not parameters")
        self.assertEqual(fxs["C.Find"]["line"], 9, "the line of the name, not of the return type")
        self.assertEqual((fxs["C.Find"]["cyclomatic"], fxs["C.Find"]["nesting"]), (1, 1), "a verbatim string over several lines hides its braces")

    def test_a_nullable_type_is_not_a_ternary(self):
        shaped, _ = csharpunits.units("class C { int? F(string? a, List<int?>? b) { int? x = a is null ? null : 1; var y = b?[0] ?? x; return (int?)y; } }")
        self.assertEqual(shaped.count("?"), 3, "the ternary and `??` are left, eight nullable marks and `?[` are gone: " + shaped)
        self.assertIn("a is null ? null : 1", shaped)


class CsharpRuntime(unittest.TestCase):
    def project(self, body: str, name: str = "App.csproj") -> Path:
        root = temp_home(self) / "app"
        (root / "src").mkdir(parents=True)
        (root / "src" / name).write_text(f"<Project Sdk=\"Microsoft.NET.Sdk\"><PropertyGroup>{body}</PropertyGroup></Project>")
        return root

    def test_the_target_framework_gives_the_language_version(self):
        self.assertEqual(runtime.csharp(self.project("<TargetFramework>net8.0</TargetFramework>"))[:2], ((12,), "C# 12 (net8.0)"))
        self.assertEqual(runtime.csharp(self.project("<TargetFrameworks>net9.0;netstandard2.0</TargetFrameworks>"))[:2], ((7, 3), "C# 7.3 (netstandard2.0)"), "the lowest target")
        self.assertEqual(runtime.csharp(self.project("<TargetFramework>net48</TargetFramework>"))[0], (7, 3))

    def test_an_explicit_language_version_wins(self):
        version, label, source = runtime.csharp(self.project("<TargetFramework>net48</TargetFramework><LangVersion>10.0</LangVersion>"))
        self.assertEqual((version, label, source), ((10,), "C# 10", "src/App.csproj LangVersion"))

    def test_nothing_declared_is_said_not_guessed(self):
        self.assertEqual(runtime.csharp(self.project("<LangVersion>latest</LangVersion>"))[0], None)


PATHS = """namespace Shop;
public class Paths
{
    private Cache _cache;

    public string Name(int tier)
    {
        switch (tier)
        {
            case 1: return "bronze";
            case 2: return "silver";
            case 3:
            case 4: return "gold";
            default: return "none";
        }
    }

    public Func<int, int> Scale(int kind) => kind switch
    {
        1 => x => x * 2,
        2 => x => x * 3,
        _ => x => x,
    };

    public bool Odd(object o) => o is int and > 0 or long and not 0;

    public string Label(Order order) => order.Label ?? order.Name ?? "none";

    public string Jump(int step)
    {
        switch (step)
        {
            case 1: goto case 2;
            case 2: return "two";
        }
        return "";
    }

    public Cache Get(Order order)
    {
        if (_cache == null) _cache = new Cache();
        var name = order != null ? order.Name : null;
        return _cache;
    }
}
"""


class CsharpPaths(unittest.TestCase):
    """The definitions settled against SonarAnalyzer.CSharp on real projects (benchmark section 33)."""
    def setUp(self):
        self.fxs = by_name(stylemetrics._csharp_functions(Path("/srv/shop/src/Shop/Paths.cs"), PATHS))

    def value(self, name: str) -> tuple:
        return self.fxs[name]["cyclomatic"], self.fxs[name]["cognitive"]

    def test_a_switch_counts_its_ways_through_not_itself(self):
        self.assertEqual(self.value("Paths.Name"), (5, 1), "four `case` labels are four paths, `default` none; one switch to read")
        self.assertEqual(self.value("Paths.Scale"), (4, 1), "three arms; the `=>` of a lambda that is an arm's value is no arm")
        self.assertEqual(self.value("Paths.Jump"), (3, 1), "`goto case 2` is a jump, not a label")

    def test_patterns_join_as_conditions_do_and_null_coalescing_is_shorthand(self):
        self.assertEqual(self.value("Paths.Odd"), (4, 3), "`and`, `or`, `and`: three paths, three sequences of operators")
        self.assertEqual(self.value("Paths.Label"), (3, 0), "`??` is a path for McCabe, shorthand for Campbell")

    def test_modernise_advice_follows_the_language_version(self):
        advice = lambda name, v: [what for _, what, _ in modernise.modernisations(self.fxs[name], {"csharp": (v, "C#", "test")})]
        self.assertEqual(advice("Paths.Name", (12,)), ["switch whose cases only return a value"])
        self.assertEqual(advice("Paths.Get", (8,)), ["`if (x == null) x = ...`", "`x != null ? x.Member : ...`"])
        self.assertEqual(advice("Paths.Get", (7, 3)), ["`x != null ? x.Member : ...`"], "`??=` came with C# 8")
        self.assertEqual(advice("Paths.Get", None), [], "no version known, no advice")


class CsharpThroughTheTool(unittest.TestCase):
    def setUp(self):
        self.home = temp_home(self)
        self.project = fixture("csharp-app", self.home / "csharp-app")
        install(self.home, self.project)
        self.found = project_cmd(self.project, self.home, "code", "find", "--yes").stdout

    def test_style_table_card_and_gate(self):
        out = project_cmd(self.project, self.home, "code", "style").stdout
        self.assertIn("runtime: C# 12 (net8.0) (src/Shop/Shop.csproj TargetFramework)", out, out)
        self.assertIn("functions analysed 17; over a limit 0", out, "Totals.g.cs is generated and never read\n" + out)
        card = project_cmd(self.project, self.home, "code", "style", "src/Shop/Orders/Order.cs:Total.get", check=False).stdout
        self.assertIn("src/Shop/Orders/Order.cs:Order.Total.get  (line 21, csharp)", card, card)
        self.assertIn("cyclomatic complexity     3   limit 10    ok", card, card)
        (self.project / "src/Shop/Orders/Bad.cs").write_text(ORDERS)
        gate = project_cmd(self.project, self.home, "code", "style", "--gate", check=False)
        self.assertIn("GATE FAILED", gate.stdout + gate.stderr)
        bad = project_cmd(self.project, self.home, "code", "style", "src/Shop/Orders/Bad.cs:badName", check=False).stdout
        self.assertIn("name `badName` is not PascalCase", bad, bad)

    def test_find_counts_the_files_and_the_other_tools_run(self):
        self.assertIn("src", self.found)
        (self.project / "src/app.py").write_text("def f(a):\n    return a\n")
        for tool in (["code", "graph"], ["code", "dead"], ["code", "clones"], ["code", "security"], ["code", "stats"]):
            r = project_cmd(self.project, self.home, *tool, check=False)
            self.assertNotIn("Traceback", r.stderr, tool)
        self.assertIn("nodes 9, edges 11", project_cmd(self.project, self.home, "code", "graph", check=False).stdout, "the script and the C# files in one graph (test_csharpgraph.py)")


if __name__ == "__main__":
    unittest.main()
