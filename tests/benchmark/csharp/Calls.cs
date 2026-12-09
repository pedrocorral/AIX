// The calls of every unit, as the compiler binds them, for tests/benchmark/csharpcallgraph.py. The list and the
// compilations are those of Edges.cs. A unit is what Units.cs lists (a method, constructor, accessor, local function or
// expression body); a call inside a lambda belongs to the unit around it. One JSON line per file: from (the line of
// the calling unit's name), file and to (the called unit), kind and receiver.
//   kind      method | local | extension | constructor | property | group (a method named, not called) | operator
//             | interface (the bound member has no body: every unit that implements or overrides it is a target)
//             | override (the bound member has a body and is virtual: the units that override it may run instead)
//             Of those units, the ones in the receiver's type or in a type below it: `order.Total()` on an `Order`
//             does not run what a sibling of `Order` overrides; `base.M()` runs the bound member alone.
//   receiver  bare `M()` | self `this.M()` | type `int.M()` | name `x.M()` | Name `Orders.M()` (a type or a property)
//             | expression `a.B.M()`, `F().M()`, `a?.M()`
// A member of a NuGet package binds to nothing and is no call here.
using System.Text.Json;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

internal static class Calls
{
    private sealed record Unit(string File, int Line);

    private sealed record Call(int From, string File, int To, string Kind, string Receiver);

    /// <summary>Prints the calls of every file in the list.</summary>
    public static void Run(IEnumerable<string> lines)
    {
        var compilations = Edges.Compile(lines);
        var bodies = Implementations(compilations);
        foreach (var tree in compilations.SelectMany(c => c.SyntaxTrees.Select(t => (model: c.GetSemanticModel(t), tree: t))))
        {
            var calls = tree.tree.GetRoot().DescendantNodes().SelectMany(n => Of(n, tree.model, bodies)).Distinct().ToList();
            Console.WriteLine(JsonSerializer.Serialize(new { file = tree.tree.FilePath, calls }));
        }
    }

    /// <summary>For each member without a body (an interface member, an abstract method): the units that implement or override it.</summary>
    private static Dictionary<string, Dictionary<Unit, HashSet<string>>> Implementations(List<CSharpCompilation> compilations)
    {
        var found = new Dictionary<string, Dictionary<Unit, HashSet<string>>>();
        foreach (var type in compilations.SelectMany(Types))
        {
            foreach (var (member, body) in type.AllInterfaces.SelectMany(i => i.GetMembers()).Select(m => (m, type.FindImplementationForInterfaceMember(m) ?? Alike(type, m))))
            {
                Pair(member, body, found);
            }
            foreach (var method in type.GetMembers().SelectMany(Methods))
            {
                for (var above = method.OverriddenMethod; above is not null; above = above.OverriddenMethod)
                {
                    Pair(above, method, found);
                }
            }
        }
        return found;
    }

    /// <summary>The member of a type, or of a type above it, with the name and the number of parameters of an interface
    /// member: what implements it when a type of a NuGet package in its signature keeps the compiler from saying so.</summary>
    private static ISymbol? Alike(INamedTypeSymbol type, ISymbol member)
    {
        var count = (member as IMethodSymbol)?.Parameters.Length;
        for (INamedTypeSymbol? t = type; t is not null && t.TypeKind != TypeKind.Interface; t = t.BaseType)
        {
            var found = t.GetMembers(member.Name).FirstOrDefault(m => m.Kind == member.Kind && (m as IMethodSymbol)?.Parameters.Length == count);
            if (found is not null)
            {
                return found;
            }
        }
        return null;
    }

    private static IEnumerable<INamedTypeSymbol> Types(CSharpCompilation compilation) =>
        compilation.SyntaxTrees.SelectMany(t => t.GetRoot().DescendantNodes().OfType<BaseTypeDeclarationSyntax>()
            .Select(d => compilation.GetSemanticModel(t).GetDeclaredSymbol(d))).OfType<INamedTypeSymbol>();

    /// <summary>The methods of a member: itself, or the accessors of a property.</summary>
    private static IEnumerable<IMethodSymbol> Methods(ISymbol? member) => member switch
    {
        IMethodSymbol m => [m],
        IPropertySymbol p => new[] { p.GetMethod, p.SetMethod }.OfType<IMethodSymbol>(),
        _ => [],
    };

    private static void Pair(ISymbol declared, ISymbol? body, Dictionary<string, Dictionary<Unit, HashSet<string>>> found)
    {
        var pairs = Methods(declared).Zip(Methods(body)).Where(p => Key(p.First) != "");   // a member of a library has no place here
        foreach (var (key, unit) in pairs.SelectMany(p => UnitsOf(p.Second).Select(u => (Key(p.First), u))))
        {
            (found.TryGetValue(key, out var units) ? units : found[key] = [])[unit] = Lineage(body!.ContainingType);
        }
    }

    /// <summary>A type, its base types and its interfaces, each by where it is declared.</summary>
    private static HashSet<string> Lineage(INamedTypeSymbol type)
    {
        var above = new List<ITypeSymbol>(type.AllInterfaces);
        for (INamedTypeSymbol? t = type; t is not null; t = t.BaseType)
        {
            above.Add(t);
        }
        return above.Select(Key).Where(k => k != "").ToHashSet();
    }

    /// <summary>The type a use is made on, by where it is declared: "" when the project does not declare it (every
    /// unit below the bound member may run), null for `base.M()` (the bound member alone runs).</summary>
    private static string? Within(SyntaxNode node, SemanticModel model)
    {
        var receiver = On(node switch { InvocationExpressionSyntax i => i.Expression, SimpleNameSyntax n => Whole(n), _ => node });
        if (receiver is BaseExpressionSyntax)
        {
            return null;
        }
        var type = receiver is null or ThisExpressionSyntax ? model.GetEnclosingSymbol(node.SpanStart)?.ContainingType : model.GetTypeInfo(receiver).Type;
        return type is INamedTypeSymbol ? Key(type) : "";
    }

    /// <summary>What a member is used on: `order` in `order.Total`, `orders` in `orders[0]`, null for a bare name.</summary>
    private static ExpressionSyntax? On(SyntaxNode whole) => whole switch
    {
        MemberAccessExpressionSyntax m => m.Expression,
        ElementAccessExpressionSyntax e => e.Expression,
        MemberBindingExpressionSyntax => whole.Ancestors().OfType<ConditionalAccessExpressionSyntax>().FirstOrDefault()?.Expression,
        _ => null,
    };

    /// <summary>Where a symbol is declared: the same text in every compilation that sees it.</summary>
    private static string Key(ISymbol symbol) =>
        string.Join("|", symbol.OriginalDefinition.DeclaringSyntaxReferences.Select(r => $"{r.SyntaxTree.FilePath}:{r.Span.Start}"));

    private static IEnumerable<Unit> UnitsOf(IMethodSymbol method)
    {
        foreach (var reference in (method.PartialImplementationPart ?? method).OriginalDefinition.DeclaringSyntaxReferences)
        {
            var node = reference.GetSyntax();
            var line = Units.Line(node is ArrowExpressionClauseSyntax ? node.Parent! : node);
            if (line is not null)
            {
                yield return new Unit(reference.SyntaxTree.FilePath, line.Value);
            }
        }
    }

    /// <summary>The calls one node makes, from the unit around it.</summary>
    private static IEnumerable<Call> Of(SyntaxNode node, SemanticModel model, Dictionary<string, Dictionary<Unit, HashSet<string>>> bodies)
    {
        var (kind, receiver) = Shape(node);
        var from = kind is null ? null : node.AncestorsAndSelf().Select(Units.Line).FirstOrDefault(l => l is not null);
        if (from is null)
        {
            yield break;
        }
        var within = Within(node, model);
        foreach (var method in Bound(node, model))
        {
            var units = UnitsOf(method).ToList();
            var below = within is null ? [] : bodies.GetValueOrDefault(Key(method.ReducedFrom ?? method), []);
            var others = below.Where(b => within == "" || b.Value.Contains(within!)).Select(b => b.Key).Except(units);
            var targets = units.Select(u => (u, Kind(kind!, method))).Concat(others.Select(u => (u, units.Count > 0 ? "override" : "interface")));
            foreach (var (unit, how) in targets.Where(t => t.u.File != node.SyntaxTree.FilePath || t.u.Line != from))
            {
                yield return new Call(from.Value, unit.File, unit.Line, how, receiver);
            }
        }
    }

    private static string Kind(string kind, IMethodSymbol method) => method switch
    {
        { MethodKind: MethodKind.PropertyGet or MethodKind.PropertySet } => "property",
        _ when kind == "name" => "group",
        _ when kind != "method" => kind,
        { MethodKind: MethodKind.LocalFunction } => "local",
        _ when method.IsExtensionMethod || method.ReducedFrom is not null => "extension",
        _ => "method",
    };

    /// <summary>What kind of use a node is and how its receiver is written; (null, "") when it is no use of a member.</summary>
    private static (string? kind, string receiver) Shape(SyntaxNode node) => node switch
    {
        InvocationExpressionSyntax i => ("method", Receiver(i.Expression)),
        BaseObjectCreationExpressionSyntax or ConstructorInitializerSyntax => ("constructor", "type"),
        ElementAccessExpressionSyntax e => ("property", Receiver(e)),
        _ when Operator(node) => ("operator", "expression"),
        SimpleNameSyntax n when !Invoked(n) && !InNameof(n) => ("name", Receiver(Whole(n))),
        _ => (null, ""),
    };

    private static bool Operator(SyntaxNode node) =>
        node is BinaryExpressionSyntax or PrefixUnaryExpressionSyntax or PostfixUnaryExpressionSyntax or CastExpressionSyntax;

    /// <summary>The member access a name ends, or the name itself.</summary>
    private static ExpressionSyntax Whole(SimpleNameSyntax name) => name.Parent switch
    {
        MemberAccessExpressionSyntax m when m.Name == name => m,
        MemberBindingExpressionSyntax b => b,
        _ => name,
    };

    private static bool Invoked(SimpleNameSyntax name) => Whole(name).Parent is InvocationExpressionSyntax i && i.Expression == Whole(name);

    private static bool InNameof(SyntaxNode node) =>
        node.Ancestors().OfType<InvocationExpressionSyntax>().Any(i => i.Expression is IdentifierNameSyntax { Identifier.Text: "nameof" });

    private static string Receiver(ExpressionSyntax expression) => expression switch
    {
        SimpleNameSyntax => "bare",
        MemberAccessExpressionSyntax { Expression: ThisExpressionSyntax or BaseExpressionSyntax } => "self",
        MemberAccessExpressionSyntax { Expression: PredefinedTypeSyntax } => "type",
        MemberAccessExpressionSyntax { Expression: IdentifierNameSyntax r } => char.IsUpper(r.Identifier.Text[0]) ? "Name" : "name",
        ElementAccessExpressionSyntax { Expression: IdentifierNameSyntax or ThisExpressionSyntax } => "name",
        _ => "expression",
    };

    /// <summary>The methods a node runs: the method called, the constructor, the accessor read or written, the operator.</summary>
    private static IEnumerable<IMethodSymbol> Bound(SyntaxNode node, SemanticModel model)
    {
        var info = model.GetSymbolInfo(node);
        var symbols = info.Symbol is null ? info.CandidateSymbols : [info.Symbol];
        foreach (var symbol in symbols)
        {
            foreach (var method in symbol is IPropertySymbol p ? Accessor(p, node) : Methods(symbol))
            {
                yield return method;
            }
        }
    }

    /// <summary>The accessor a use of a property runs: the setter when the property is assigned, else the getter.</summary>
    private static IEnumerable<IMethodSymbol> Accessor(IPropertySymbol property, SyntaxNode node)
    {
        var whole = node is SimpleNameSyntax n ? Whole(n) : node;
        var written = whole.Parent is AssignmentExpressionSyntax a && a.Left == whole;
        var compound = written && !whole.Parent!.IsKind(SyntaxKind.SimpleAssignmentExpression);
        return new[] { written ? property.SetMethod : property.GetMethod, compound ? property.GetMethod : null }.OfType<IMethodSymbol>();
    }
}
