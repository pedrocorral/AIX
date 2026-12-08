"""C# in `aix code graph`, `dead`, `clones` and the contract of an isolation, read without a compiler (csharpedges,
csharpcalls; Roslyn's semantic model is the referee of tests/benchmark/csharpgraph.py). C# has no import of a file:
an edge goes to the file that declares a type the code names, when the type's namespace is visible (its own, the
ones around it, a `using`, a `global using` of its project), or an extension method it calls; a partial type is one
node; a name two projects declare is the nearest one. Calls resolve by the declared type of their receiver, an
interface to what implements it. @tests TS-KIT-001"""
import subprocess, sys, unittest

from helpers import KIT, env, fixture, install, project_cmd, temp_home

SCRIPTS = KIT / ".aix" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import csharpedges, isosurface  # noqa: E402

PROJECT = '<Project Sdk="Microsoft.NET.Sdk"><ItemGroup>{refs}</ItemGroup></Project>'
FILES = {
    "App/App.csproj": PROJECT.format(refs='<ProjectReference Include="..\\Core\\Core.csproj" />'),
    "App/Usings.cs": "global using Core.Text;\n",
    "App/Program.cs": "using Core.Orders;\nnamespace App;\n[Audited]\nclass Program { static void Main() { var o = new Order(); o.Brand.Show(); Slug.Of(\"a\"); Post.Send(); } }\n",
    "App/Post.cs": "namespace App;\nstatic class Post { public static void Send() { } }\n",
    "App/Views/Page.cs": "namespace App.Views;\nclass Page { Program? owner; Core.Legal.Terms? terms; Inner? none; }\n",
    "Core/Core.csproj": PROJECT.format(refs=""),
    "Core/Orders/Order.cs": "namespace Core.Orders;\npublic partial class Order { public Brand Brand = new(); public class Inner { } }\n",
    "Core/Orders/Order.Rules.cs": "namespace Core.Orders;\npublic partial class Order { bool Valid() => Brand is not null; }\n",
    "Core/Orders/Brand.cs": "namespace Core.Orders;\npublic class Brand { }\npublic class AuditedAttribute : System.Attribute { }\n",
    "Core/Orders/BrandExtensions.cs": "namespace Core.Orders\n{\n    public static class BrandExtensions { public static void Show(this Brand brand) { } }\n}\n",
    "Core/Text/Slug.cs": "namespace Core.Text;\npublic static class Slug { public static string Of(string s) => s; }\n",
    "Core/Legal/Terms.cs": "namespace Core.Legal;\npublic class Terms { }\npublic class Hidden { }\n",
    "Core/Post.cs": "namespace App;\npublic static class Post { public static void Send() { } }\n",
    "Other/Other.csproj": PROJECT.format(refs=""),
    "Other/Brand.cs": "namespace Core.Orders;\npublic class Brand { }\n",
}


class CsharpEdges(unittest.TestCase):
    def setUp(self):
        self.root = temp_home(self)
        for name, text in FILES.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(text)
        self.idx = csharpedges.Index(sorted(self.root.rglob("*.cs")))

    def edges(self, name: str) -> list:
        found = csharpedges.module_edges(self.root / name, self.idx)
        return sorted({str(csharpedges.node_of(f, self.idx).relative_to(self.root)) for f in found})

    def test_a_named_type_is_an_edge_when_its_namespace_is_visible(self):
        program = self.edges("App/Program.cs")
        self.assertIn("Core/Orders/Order.cs", program, "`using Core.Orders;`")
        self.assertIn("Core/Text/Slug.cs", program, "a `global using` of the project, in another file")
        self.assertIn("Core/Orders/BrandExtensions.cs", program, "an extension method called, its class never named")
        self.assertIn("Core/Orders/Brand.cs", program, "`[Audited]` is `AuditedAttribute`; `o.Brand` alone would name a member, not the type")
        page = self.edges("App/Views/Page.cs")
        self.assertEqual(page, ["App/Program.cs", "Core/Legal/Terms.cs"],
                         "the namespace around its own; a full name without a using; `Inner` is nested in `Order` and not visible bare")

    def test_a_name_two_projects_declare_is_the_nearest_one(self):
        self.assertIn("App/Post.cs", self.edges("App/Program.cs"))
        self.assertNotIn("Core/Post.cs", self.edges("App/Program.cs"), "its own project wins over a referenced one")
        self.assertNotIn("Other/Brand.cs", self.edges("App/Program.cs"), "a referenced project wins over one it does not reference")

    def test_a_partial_type_is_one_node(self):
        parts = {csharpedges.node_of(self.root / f"Core/Orders/{n}", self.idx).name for n in ("Order.cs", "Order.Rules.cs")}
        self.assertEqual(parts, {"Order.cs"}, "the file with the shortest path stands for both")
        self.assertNotIn("Core/Orders/Order.Rules.cs", self.edges("App/Program.cs"))

    def test_the_contract_of_a_file(self):
        names = isosurface.surface(KIT / "tests/fixtures/csharp-app/src/Shop/Orders/IOrderStore.cs")
        self.assertEqual(names, {"IOrderStore": "interface", "IOrderStore.Load(int)": "method", "IOrderStore.Save(Order)": "method"})
        service = isosurface.surface(KIT / "tests/fixtures/csharp-app/src/Shop/Orders/OrderService.cs")
        self.assertIn("OrderService.Discount(Order, string?)", service, "parameter types name the overload; the local function inside is no contract")
        self.assertNotIn("OrderService.Rate(string)", service)
        self.assertEqual(isosurface.breaking({"OrderService.Tier(Order)": "method"}, service, "csharp"), [])
        self.assertEqual(isosurface.breaking({"OrderService.Tier(int)": "method"}, service, "csharp"), [("OrderService.Tier(int)", "removed")])


class CsharpThroughTheTools(unittest.TestCase):
    def setUp(self):
        self.home = temp_home(self)
        self.project = fixture("csharp-app", self.home / "csharp-app")
        install(self.home, self.project)
        project_cmd(self.project, self.home, "code", "find", "--yes")

    def out(self, *args) -> str:
        return project_cmd(self.project, self.home, "code", *args, check=False).stdout

    def test_module_graph_and_dead_modules(self):
        graph = self.out("graph")
        self.assertIn("nodes 8, edges 11", graph, "nine files read (Totals.g.cs is generated), the two parts of OrderRepository one node\n" + graph)
        self.assertIn("cycles 0", graph)
        dead = self.out("dead", "--functions")
        self.assertIn("entry modules (live by definition): 2", dead, "top-level statements and the test\n" + dead)
        self.assertIn("DEAD MODULES 1", dead)
        self.assertIn("src/Shop/Legacy/OldExport.cs", dead)
        for name in ("OrderService.Discount", "PriceExtensions.Rounded"):
            self.assertIn(name, dead, "nothing names it")
        for name in ("OrderRepository.Save", "OrderRepository.Note", "PriceExtensions.WithTax", "OrderService.Rate", "Find_returns_null"):
            self.assertNotIn(name, dead, "named by the interface, by the other part, by the program, by its unit; a test")

    def test_calls_resolve_by_the_declared_type_of_the_receiver(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import csharpcalls\n"
                "for a, b in sorted(csharpcalls.function_graph(['src', 'tests'])[1]): print(a.split(':')[1], '->', b.split(':')[1])")
        edges = subprocess.run([sys.executable, "-c", code, str(self.project / ".aix" / "scripts")], cwd=self.project, env=env(self.home),
                               capture_output=True, text=True, check=True).stdout.splitlines()
        self.assertEqual(edges, ["OrderRepository.Save -> OrderRepository.Note",
                                 "OrderService.Discount -> OrderService.Rate",
                                 "OrderService.Discount -> OrderService.Tier",
                                 "OrderService.Find -> OrderRepository.Load",
                                 "OrderServiceTests.Find_returns_null_for_an_unknown_id -> OrderService.Find"],
                         "another part of the partial type; a local function; the same type; an interface to what implements it; `var x = new T()`")
        self.assertIn("resolved calls 5 of 5", self.out("graph", "--functions"))

    def test_clones_and_the_tools_that_do_not_read_csharp_yet(self):
        clones = self.out("clones")
        self.assertIn("exact clone groups 1", clones, clones)
        self.assertIn("OldExport.Csv (l.10), src/Shop/Legacy/OldExport.cs:OldExport.Tsv (l.22)", clones)
        for tool in (["security"], ["tests"], ["isolations"], ["stats"]):
            r = project_cmd(self.project, self.home, "code", *tool, check=False)
            self.assertNotIn("Traceback", r.stderr + r.stdout, tool)


if __name__ == "__main__":
    unittest.main()
