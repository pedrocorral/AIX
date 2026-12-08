using Shop.Orders;
using Shop.Pricing;

var service = new OrderService(new OrderRepository());
var order = service.Find(1);
Console.WriteLine(order is null ? "no order" : $"{order.Customer}: {service.Tier(order)}, {order.Total.WithTax()}");
