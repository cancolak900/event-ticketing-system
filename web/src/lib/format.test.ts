import { expect, test } from "vitest";
import { dateTime, fromLocalInput, money, parseMoney, plural, toLocalInput } from "./format";

test("prices show kurus only when there are any", () => {
  expect(money(45000)).toBe("₺450");
  expect(money(1234550)).toBe("₺12,345.50");
  expect(money(0)).toBe("₺0");
});

test.each([["450", 45000], ["450,5", 45050], ["450.05", 45005], [" 0 ", 0], ["", null], ["-5", null], ["12.345", null], ["abc", null]])(
  "typed price %j is %j", (text, kurus) => expect(parseMoney(text)).toBe(kurus));

test("a UTC time is shown on the Istanbul day", () => {
  expect(dateTime("2027-02-19T22:30:00Z")).toBe("Sat 20 Feb, 01:30");
});

test("form dates round-trip through UTC", () => {
  expect(fromLocalInput("2027-02-19T20:30")).toBe("2027-02-19T17:30:00.000Z");
  expect(toLocalInput("2027-02-19T17:30:00Z")).toBe("2027-02-19T20:30");
});

test("plural", () => {
  expect([plural(1, "ticket"), plural(2, "ticket"), plural(0, "ticket")]).toEqual(["1 ticket", "2 tickets", "0 tickets"]);
});
