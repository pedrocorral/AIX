// SonarAnalyzer.CSharp as the second referee: its cognitive (S3776) and cyclomatic (S1541) complexity per unit,
// read from the rule messages with both thresholds at their lowest, so that every unit above it is reported.
// The analyzer assembly comes from the NuGet package, unpacked in BENCH_DIR; the files are compiled together
// without their project (the two rules read syntax). One JSON line per finding: file, line, rule, value.
using System.Collections.Immutable;
using System.Reflection;
using System.Text.Json;
using System.Text.RegularExpressions;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.Diagnostics;
using Microsoft.CodeAnalysis.Text;

internal static class Sonar
{
    private static readonly string[] Rules = ["S3776", "S1541"];

    private const string Settings = """
        <?xml version="1.0" encoding="UTF-8"?>
        <AnalysisInput><Settings/><Rules>
          <Rule><Key>S3776</Key><Parameters>
            <Parameter><Key>threshold</Key><Value>0</Value></Parameter>
            <Parameter><Key>propertyThreshold</Key><Value>0</Value></Parameter>
          </Parameters></Rule>
          <Rule><Key>S1541</Key><Parameters>
            <Parameter><Key>maximumFunctionComplexityThreshold</Key><Value>1</Value></Parameter>
          </Parameters></Rule>
        </Rules></AnalysisInput>
        """;

    /// <summary>Runs the two rules on the files and prints what they report.</summary>
    public static async Task Run(string analyzerPath, IEnumerable<string> paths)
    {
        var trees = paths.Select(p => CSharpSyntaxTree.ParseText(Units.FirstBranch(File.ReadAllText(p)), path: p));
        var options = new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary)
            .WithSpecificDiagnosticOptions(Rules.ToDictionary(r => r, _ => ReportDiagnostic.Warn));
        var references = new[] { MetadataReference.CreateFromFile(typeof(object).Assembly.Location) };
        var compilation = CSharpCompilation.Create("benchmark", trees, references, options);
        var files = ImmutableArray.Create<AdditionalText>(new SettingsFile(Settings));
        var withAnalyzers = compilation.WithAnalyzers(Load(analyzerPath, Rules), new AnalyzerOptions(files));
        foreach (var d in await withAnalyzers.GetAnalyzerDiagnosticsAsync())
        {
            Print(d);
        }
    }

    private static void Print(Diagnostic d)
    {
        var value = Regex.Match(d.GetMessage(), @"(?:from|is) (\d+)");
        if (!Rules.Contains(d.Id) || !value.Success)
        {
            Console.Error.WriteLine($"{d.Id}: {d.GetMessage()}");
            return;
        }
        var at = d.Location.GetLineSpan();
        Console.WriteLine(JsonSerializer.Serialize(new { file = at.Path, line = at.StartLinePosition.Line + 1, rule = d.Id, value = int.Parse(value.Groups[1].Value) }));
    }

    /// <summary>The analyzers of the assembly that report one of the rules.</summary>
    internal static ImmutableArray<DiagnosticAnalyzer> Load(string path, string[] rules)
    {
        var types = Loadable(Assembly.LoadFrom(path))
            .Where(t => !t.IsAbstract && typeof(DiagnosticAnalyzer).IsAssignableFrom(t) && t.GetConstructor(Type.EmptyTypes) is not null);
        return [.. types.Select(t => (DiagnosticAnalyzer)Activator.CreateInstance(t)!).Where(a => a.SupportedDiagnostics.Any(d => rules.Contains(d.Id)))];
    }

    /// <summary>The types that load here: the code fixes of the package need the IDE's assemblies, the analyzers do not.</summary>
    private static IEnumerable<Type> Loadable(Assembly assembly)
    {
        try
        {
            return assembly.GetTypes();
        }
        catch (ReflectionTypeLoadException e)
        {
            return e.Types.Where(t => t is not null)!;
        }
    }

    internal sealed class SettingsFile(string settings) : AdditionalText
    {
        public override string Path => "SonarLint.xml";

        public override SourceText GetText(CancellationToken cancellationToken = default) => SourceText.From(settings);
    }
}
