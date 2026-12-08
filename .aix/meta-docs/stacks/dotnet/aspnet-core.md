---
id: META-STACK-DOTNET
title: ASP.NET Core mapping
---
# ASP.NET Core mapping
- Layout: one solution, `backend/src/<App>.<Domain>/{Controllers,Contracts,Services,Models,Repositories,Adapters/{EfCore,Memory}}` or one project per layer of a domain when it grows; same roles as `../../architecture/project-layout.md`; tests mirror in `backend/tests/<App>.<Domain>.Tests`.
- Controllers (or minimal API endpoint groups) thin: bind, validate, call one service, map the result; request and response types are records in `Contracts`, never an entity.
- Domain models are plain classes and records; EF Core lives in `Adapters/EfCore`: the `DbContext`, `IEntityTypeConfiguration<T>` classes and migrations. No EF attribute on a domain class, no `DbContext` in a service.
- Ports are interfaces in `Repositories`; the adapter implements them; `IQueryable` never crosses the port (a specification or a named query method does).
- Unit of work = one `DbContext` per request and one `SaveChangesAsync` in the service (or a `IUnitOfWork` port); repositories never save.
- Composition = `Program.cs` and one `Add<Domain>(this IServiceCollection)` extension per domain; the adapter is chosen there from configuration (`Persistence:Backend`); options bound with `IOptions<T>` and validated at start (`ValidateOnStart`).
- Tests: xUnit, NSubstitute at boundaries, Testcontainers for the database, `WebApplicationFactory<Program>` for functional tests, NetArchTest (or ArchUnitNET) for the dependency rule.
- Security: ASP.NET Core authentication and policies; authorisation decided in services or handlers, not only by `[Authorize]` on a controller; anti-forgery on forms; `dotnet list package --vulnerable --include-transitive` in CI next to `aix code vulnerabilities --cve`.

## Readability limits in the analyzers (same numbers as `aix code style`, `conventions/readability.md`)
- SonarAnalyzer.CSharp: `S3776` cognitive complexity ≤ 15, `S1541` cyclomatic complexity ≤ 10, `S134` nesting ≤ 4, `S107` parameters ≤ 5, `S138` method length ≤ 60 lines (set the thresholds in `SonarLint.xml`; the defaults differ).
- .NET analyzers: `CA1502` (cyclomatic complexity, threshold in `CodeMetricsConfig.txt`), `CA1506` (class coupling); naming through `.editorconfig` (`dotnet_naming_rule`).
- The kit counts as Sonar does: each `case` label and each `switch` expression arm is a path; `??` is not cognitive complexity.

## What the `aix code` tools read in C#
- `style`, `stats`: units from the text (methods, constructors, accessors, local functions, lambdas inside their unit); generated files (`*.g.cs`, `*.Designer.cs`) are skipped.
- `graph`, `dead`, `clones`, `isolations`: C# has no import of a file. An edge is a type the file names whose namespace it can see; the files of a partial type are one node. Dead code never lists controllers, hosted services, handlers, tests or types a Razor or XAML page names.
- `security`, `vulnerabilities --taint`: rules on `.cs`, `.cshtml` and `.razor`; taint from action parameters, binding attributes, minimal API handlers and `Request.*`.
- `vulnerabilities --cve`, `sbom`, `licenses`: NuGet from `packages.lock.json`, else the restore (`obj/project.assets.json`), else the direct `PackageReference` lines only. Commit the lock file.
