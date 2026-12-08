// SonarAnalyzer.CSharp as the referee of `aix code security` on C#: its security rules and hotspots that read
// one file (no taint: that engine is not in the open analyzer). The files are compiled together against the
// shared frameworks of the SDK (.NET and ASP.NET Core), so a rule that needs a type of a NuGet package
// (JwtBearer, Dapper, Newtonsoft.Json) stays silent. One JSON line per finding: file, line, rule, message.
using System.Collections.Immutable;
using System.Text.Json;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.Diagnostics;

internal static class Security
{
    private static readonly string[] Rules =
    [
        "S2077", "S2245", "S4790", "S5542", "S5547", "S2092", "S3330", "S5122", "S4502", "S4830", "S5773", "S2755",
        "S2068", "S6418", "S5659", "S6781", "S4036", "S2257", "S4423", "S5332", "S2053", "S3329", "S4426", "S5445",
        "S5443", "S6444", "S5753", "S2115", "S4792", "S5693", "S6377",
    ];

    /// <summary>Runs the security rules on the files and prints what they report.</summary>
    public static async Task Run(string analyzerPath, IEnumerable<string> paths)
    {
        var trees = paths.Select(p => CSharpSyntaxTree.ParseText(Units.FirstBranch(File.ReadAllText(p)), path: p));
        var options = new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary)
            .WithSpecificDiagnosticOptions(Rules.ToDictionary(r => r, _ => ReportDiagnostic.Warn));
        var compilation = CSharpCompilation.Create("benchmark", trees, Frameworks(), options);
        var settings = "<AnalysisInput><Settings/><Rules>" + string.Concat(Rules.Select(r => $"<Rule><Key>{r}</Key></Rule>")) + "</Rules></AnalysisInput>";
        var files = ImmutableArray.Create<AdditionalText>(new Sonar.SettingsFile(settings));
        var withAnalyzers = compilation.WithAnalyzers(Sonar.Load(analyzerPath, Rules), new AnalyzerOptions(files));
        foreach (var d in (await withAnalyzers.GetAnalyzerDiagnosticsAsync()).Where(d => Rules.Contains(d.Id)))
        {
            var at = d.Location.GetLineSpan();
            Console.WriteLine(JsonSerializer.Serialize(new { file = at.Path, line = at.StartLinePosition.Line + 1, rule = d.Id, message = d.GetMessage() }));
        }
    }

    /// <summary>The managed assemblies of every shared framework beside the running one (.NET, ASP.NET Core).</summary>
    private static List<MetadataReference> Frameworks()
    {
        var shared = Path.GetDirectoryName(Path.GetDirectoryName(Path.GetDirectoryName(typeof(object).Assembly.Location)))!;
        return [.. Directory.EnumerateFiles(shared, "*.dll", SearchOption.AllDirectories).Where(Managed).Select(p => (MetadataReference)MetadataReference.CreateFromFile(p))];
    }

    private static bool Managed(string path)
    {
        try
        {
            System.Reflection.AssemblyName.GetAssemblyName(path);
            return true;
        }
        catch (BadImageFormatException)
        {
            return false;
        }
    }
}
