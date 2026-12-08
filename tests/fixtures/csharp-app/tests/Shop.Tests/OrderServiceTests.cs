using Shop.Orders;
using Xunit;

namespace Shop.Tests;

public class OrderServiceTests
{
    [Fact]
    public void Find_returns_null_for_an_unknown_id()
    {
        var service = new OrderService(new OrderRepository());
        Assert.Null(service.Find(99));
    }
}
