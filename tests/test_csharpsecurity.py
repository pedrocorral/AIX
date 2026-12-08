"""C# in `aix code security` and the taint paths of `aix code vulnerabilities` (csharprules, csharptaint on the
shared walker; SonarAnalyzer.CSharp is the referee of tests/benchmark/csharpsecurity.py). Input is the parameters
of an action, a binding attribute, a minimal API handler and `Request.*`; what the container injects is not. An
object initialiser over several lines is one statement; a call with a tainted argument is followed into another
file by name and arity; `int.Parse` and encoders clean; a redirect whose target went through `Url.IsLocalUrl` is
checked; a test project (`Shop.Tests/`) is listed, not gated. @tests TS-KIT-001"""
import re, unittest

from helpers import install, project_cmd, temp_home

SAMPLES = {
    "src/Shop/Controllers/OrdersController.cs": """namespace Shop.Controllers;
public class OrdersController : Controller
{
    private readonly OrderRepository _orders;
    public IActionResult Checkout(CheckoutModel model, ILogger<OrdersController> log)
    {
        var order = new Order
        {
            Name = model.ShipTo,
            City = model.City,
        };
        _orders.Create(order);
        _orders.Find(model.ShipTo);
        log.LogInformation("done");
        return View();
    }
    public IActionResult Open(string name, string id)
    {
        var n = int.Parse(id);
        var rows = _orders.ById(n);
        var text = System.IO.File.ReadAllText("/data/" + name);
        return Content(text);
    }
    public IActionResult Back(string returnUrl, string next)
    {
        if (Url.IsLocalUrl(returnUrl))
        {
            return Redirect(returnUrl);
        }
        return Redirect(next);
    }
    private IActionResult Helper(string anything) => Redirect(anything);
}
""",
    "src/Shop/Data/OrderRepository.cs": """namespace Shop.Data;
public class OrderRepository
{
    public void Create(Order order)
    {
        var sql = "INSERT INTO Orders (Name, City) VALUES (" +
            $"'{order.Name}', '{order.City}')";
        var command = _connection.CreateCommand();
        command.CommandText = sql;
        command.ExecuteNonQuery();
    }
    public Order Find(string name)
    {
        return _connection.QueryFirst<Order>("SELECT * FROM Orders WHERE Name = @name", new { name });
    }
    public Order ById(int id) => _connection.QueryFirst<Order>($"SELECT * FROM Orders WHERE Id = {id}");
}
""",
    "src/Shop/Program.cs": """var app = WebApplication.CreateBuilder(args).Build();
app.MapGet("/run", (string tool, IToolService tools) =>
{
    Process.Start("sh", "-c " + tool);
    return Results.Ok();
});
app.Run();
""",
    "src/Shop/Api/FilesController.cs": """namespace Shop.Api;
[ApiController]
public class FilesController : ControllerBase
{
    [HttpGet]
    public async Task<string> Fetch([FromQuery] string url)
    {
        var page = Request.Query["page"];
        Response.WriteAsync("<p>" + page + "</p>");   // aix: accepted VUL-WEB-001 demo page
        return await _http.GetStringAsync(url);
    }
}
""",
    "src/Shop/Startup.cs": """namespace Shop;
public class Startup
{
    void Configure(Options options, string name)
    {
        var random = new Random();
        var hash = MD5.Create();
        options.Cookie.HttpOnly = false;
        options.TokenValidationParameters = new TokenValidationParameters { ValidateIssuer = false };
        options.RequireHttpsMetadata = false;
        handler.ServerCertificateCustomValidationCallback = (m, c, ch, e) => true;
        var settings = new JsonSerializerSettings { TypeNameHandling = TypeNameHandling.All };
        var connection = "Server=db;Database=shop;User Id=sa;Password=Sup3rSecret";
        var fromConfig = "Server=db;Database=shop;User Id=sa;Password={password}";
        var query = $@"SELECT * FROM Orders WHERE Name = '{name}'
            ORDER BY Id";
        db.Query<Order>(query);
        db.Execute("DELETE FROM Orders WHERE Id = " + name);
    }
}
""",
    "src/Shop/Views/Orders/Show.cshtml": "<div>@Html.Raw(Model.Note)</div>\n",
    "tests/Shop.Tests/OrdersControllerTests.cs": """namespace Shop.Tests;
public class OrdersControllerTests : Controller
{
    public void Raw(string q) { db.Execute("DELETE FROM t WHERE n = " + q); }
}
""",
}
RULES = ("non-cryptographic randomness", "weak hash", "cookie marked not secure", "token validation switched off", "token metadata fetched without HTTPS",
         "TLS certificate validation switched off", "unsafe deserialisation", "password in a connection string")


class CsharpSecurity(unittest.TestCase):
    def setUp(self):
        self.home = temp_home(self); self.project = self.home / "app"
        for name, src in SAMPLES.items():
            (self.project / name).parent.mkdir(parents=True, exist_ok=True)
            (self.project / name).write_text(src, encoding="utf-8")
        install(self.home, self.project)
        self.taint = project_cmd(self.project, self.home, "code", "vulnerabilities", "--taint", "src", "tests").stdout
        self.rules = project_cmd(self.project, self.home, "code", "security", "src", "tests").stdout

    def hits(self, file: str) -> list:
        return sorted((int(m.group(1)), m.group(2)) for m in re.finditer(rf"{re.escape(file)}:(\d+)  input reaches ([^(]+?) \(", self.taint))

    def test_an_action_parameter_reaches_sql_in_another_file_through_an_object_initialiser(self):
        """`model` taints `order` (the initialiser is one statement), `Create(order)` is followed by name and arity;
        `Find` takes the value as a parameter and `ById` a parsed number: neither is a finding."""
        self.assertEqual(self.hits("OrderRepository.cs"), [(9, "SQL statement")], self.taint)
        self.assertRegex(self.taint, r"argument of Create in src/Shop/Data/OrderRepository\.cs: order = \.\.\. from argument of Checkout: model: an action parameter")

    def test_sources_sanitisers_and_the_checked_redirect(self):
        """A file path from an action parameter; of the two redirects only the unchecked one; a private method is not
        an action; the injected logger is not input."""
        self.assertEqual(self.hits("OrdersController.cs"), [(21, "file path"), (30, "redirect target")], self.taint)

    def test_minimal_api_binding_attribute_and_request(self):
        self.assertEqual(self.hits("Program.cs"), [(4, "shell command")], self.taint)
        self.assertEqual(self.hits("FilesController.cs"), [(9, "HTML response"), (10, "outbound request URL")], self.taint)
        self.assertRegex(self.taint, r"FilesController\.cs:9 .*\[accepted: demo page\]")
        self.assertRegex(self.taint, r"url: \[FromQuery\]")

    def test_rules(self):
        for title in RULES:
            self.assertRegex(self.rules, rf"Startup\.cs:\d+  {title}", self.rules)
        self.assertEqual(len(re.findall(r"Startup\.cs:\d+  password in a connection string", self.rules)), 1, self.rules)   # not the one with a placeholder
        self.assertRegex(self.rules, r"Startup\.cs:17  SQL built from strings, executed below")   # a verbatim string over two lines
        self.assertRegex(self.rules, r"Startup\.cs:18  SQL built from strings \(")
        self.assertRegex(self.rules, r"Show\.cshtml:1  HTML written without encoding")

    def test_a_test_project_is_listed_not_gated(self):
        self.assertRegex(self.taint, r"OrdersControllerTests\.cs:4 .*\[test\]")
        self.assertRegex(self.rules, r"OrdersControllerTests\.cs:4  SQL built from strings .*\[test\]")
        r = project_cmd(self.project, self.home, "code", "vulnerabilities", "--taint", "--gate", "tests", check=False)
        self.assertIn("GATE PASSED", r.stdout)
        r = project_cmd(self.project, self.home, "code", "vulnerabilities", "--taint", "--gate", "src", check=False)
        self.assertIn("GATE FAILED", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
