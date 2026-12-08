namespace Shop.Orders;

/// <summary>One line of an order.</summary>
public record Line(string Sku, int Quantity, decimal Price)
{
    public decimal Total => Quantity * Price;
}

/// <summary>An order and its lines.</summary>
public class Order(int id, string? customer = null)
{
    private readonly List<Line> _lines = new();

    public int Id { get; } = id;
    public string Customer { get; } = customer ?? "anonymous";
    public IReadOnlyList<Line> Lines => _lines;

    /// <summary>The sum of the lines, never negative.</summary>
    public decimal Total
    {
        get
        {
            var sum = 0m;
            foreach (var line in _lines)
            {
                sum += line.Total;
            }
            return sum < 0 ? 0 : sum;
        }
    }

    /// <summary>Adds a line; a line without a quantity is refused.</summary>
    public void Add(Line line)
    {
        if (line.Quantity <= 0)
        {
            throw new ArgumentException($"no quantity for {line.Sku}", nameof(line));
        }
        _lines.Add(line);
    }
}
