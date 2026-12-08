namespace Shop.Pricing;

/// <summary>What a price becomes on an invoice.</summary>
public static class PriceExtensions
{
    private const decimal StandardRate = 0.21m;

    /// <summary>The amount with tax on top.</summary>
    public static decimal WithTax(this decimal amount, decimal rate = StandardRate) => amount * (1 + rate);

    /// <summary>The amount in whole cents.</summary>
    public static decimal Rounded(this decimal amount) => Math.Round(amount, 2);
}
