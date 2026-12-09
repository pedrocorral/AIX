// What each C# file depends on, as the compiler binds it, for tests/benchmark/csharpgraph.py. The list gives each
// file with its project (`file<TAB>project`) and what each project references (`ref<TAB>project<TAB>other`): one
// compilation per project, against the runtime's own assemblies and the compilations it references. A name from a
// NuGet package binds to nothing and is no edge, a name the project declares binds to its declaration. One JSON line per file: the files
// that declare what it names, each with how it is named: `type` (a type written in the code), `extension` (an
// extension method called), `member` (a method, property, field or event of a type the file may never name).
using System.Text.Json;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

internal static class Edges
{
    /// <summary>Prints the edges of every file in the list.</summary>
    public static void Run(IEnumerable<string> lines)
    {
        foreach (var compilation in Compile(lines))
        {
            Print(compilation);
        }
    }

    /// <summary>One compilation per project of the list, each against the runtime and the projects it references.</summary>
    internal static List<CSharpCompilation> Compile(IEnumerable<string> lines)
    {
        var rows = lines.Select(l => l.Split('\t')).ToList();
        var files = rows.Where(r => r[0] != "ref").ToLookup(r => r[1], r => r[0]);
        var references = rows.Where(r => r[0] == "ref").ToLookup(r => r[1], r => r[2]);
        var platform = ((string)AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES")!).Split(Path.PathSeparator)
            .Select(p => (MetadataReference)MetadataReference.CreateFromFile(p)).ToList();
        var built = new Dictionary<string, CSharpCompilation>();
        return [.. files.Select(f => Build(f.Key, files, references, platform, built))];
    }

    /// <summary>The compilation of one project, the ones it references built first.</summary>
    private static CSharpCompilation Build(string project, ILookup<string, string> files, ILookup<string, string> references,
        List<MetadataReference> platform, Dictionary<string, CSharpCompilation> built)
    {
        if (built.TryGetValue(project, out var done))
        {
            return done;
        }
        var trees = files[project].Select(p => CSharpSyntaxTree.ParseText(Units.FirstBranch(File.ReadAllText(p)), path: p));
        var others = references[project].Where(files.Contains).Select(r => Build(r, files, references, platform, built).ToMetadataReference()).ToList();
        return built[project] = CSharpCompilation.Create("p" + built.Count, trees, platform.Concat(others),   // the list is built first: each assembly its own name
            new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary));
    }

    private static void Print(CSharpCompilation compilation)
    {
        foreach (var tree in compilation.SyntaxTrees)
        {
            var model = compilation.GetSemanticModel(tree);
            var found = new Dictionary<string, SortedSet<string>>();
            foreach (var name in tree.GetRoot().DescendantNodes().OfType<SimpleNameSyntax>())
            {
                Record(model.GetSymbolInfo(name), tree.FilePath, found);
            }
            var edges = found.OrderBy(e => e.Key).Select(e => new { to = e.Key, how = e.Value });
            Console.WriteLine(JsonSerializer.Serialize(new { file = tree.FilePath, edges }));
        }
    }

    private static void Record(SymbolInfo info, string from, Dictionary<string, SortedSet<string>> found)
    {
        var symbols = info.Symbol is null ? info.CandidateSymbols : [info.Symbol];
        foreach (var symbol in symbols.Select(s => s.OriginalDefinition))
        {
            var how = How(symbol);
            var declared = how is null ? [] : Declared(symbol).Where(path => path != from);
            foreach (var path in declared)
            {
                (found.TryGetValue(path, out var kinds) ? kinds : found[path] = []).Add(how!);
            }
        }
    }

    private static string? How(ISymbol symbol) => symbol switch
    {
        INamedTypeSymbol => "type",
        IMethodSymbol { MethodKind: MethodKind.Constructor } => "type",
        IMethodSymbol m when m.IsExtensionMethod || m.ReducedFrom is not null => "extension",
        IMethodSymbol or IPropertySymbol or IFieldSymbol or IEventSymbol => "member",
        _ => null,
    };

    /// <summary>The files a symbol is declared in: its own for a member, every part for a partial type.</summary>
    private static IEnumerable<string> Declared(ISymbol symbol)
    {
        var declared = symbol is IMethodSymbol { ReducedFrom: { } full } ? full : symbol;
        return declared.DeclaringSyntaxReferences.Select(r => r.SyntaxTree.FilePath).Distinct();
    }
}
