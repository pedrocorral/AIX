using System.Text;
using Shop.Orders;

namespace Shop.Legacy;

/// <summary>The export the first shop had; nothing names it any more.</summary>
public class OldExport
{
    /// <summary>One line per order line, separated by commas.</summary>
    public string Csv(Order order)
    {
        var text = new StringBuilder();
        foreach (var line in order.Lines)
        {
            text.Append(line.Sku).Append(',').Append(line.Quantity).Append(',').Append(line.Price);
            text.AppendLine();
        }
        return text.ToString();
    }

    /// <summary>One line per order line, separated by tabs.</summary>
    public string Tsv(Order order)
    {
        var rows = new StringBuilder();
        foreach (var item in order.Lines)
        {
            rows.Append(item.Sku).Append('\t').Append(item.Quantity).Append('\t').Append(item.Price);
            rows.AppendLine();
        }
        return rows.ToString();
    }
}
