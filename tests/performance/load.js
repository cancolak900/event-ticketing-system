// k6 scenarios for a deployed system. Normally started by run.py, which prepares the data and collects results.
//   SCENARIO=search|details|booking  VUS=10  DURATION=40s  BASE=https://api...  DATA=/work/data.json
import { check } from "k6";
import http from "k6/http";
import { Counter, Trend } from "k6/metrics";

const { SCENARIO, BASE, VUS, DURATION = "40s", DATA } = __ENV;
const data = JSON.parse(open(DATA));
const api = BASE + "/api/v1";

const rejected = new Counter("business_rejections"); // a correct "no", for example 409 sold out
const booked = new Counter("bookings_created");
const unexpected = new Counter("unexpected_rejections"); // a 409 for any other reason than missing tickets
const broken = new Counter("infrastructure_errors"); // 5xx, 429, timeouts and lost connections
const hits = new Counter("cache_hits");
const misses = new Counter("cache_misses");
const bypasses = new Counter("cache_bypasses");
const hitTime = new Trend("hit_duration", true);
const missTime = new Trend("miss_duration", true);

export const options = {
  scenarios: { load: { executor: "constant-vus", vus: Number(VUS), duration: DURATION, gracefulStop: "10s" } },
  summaryTrendStats: ["avg", "med", "p(95)", "p(99)", "max"],
};

const words = ["", "jazz", "istanbul", "ankara", "stage", "night", "izmir", "cats", "open", "low"];
const pick = (list) => list[Math.floor(Math.random() * list.length)];

const requests = {
  search() {
    const category = pick(["", "CONCERT", "THEATRE", "SPORT"]);
    const q = pick(words);
    return http.get(`${api}/events?quantity=${1 + Math.floor(Math.random() * 4)}&pageSize=12` +
      (q && `&q=${q}`) + (category && `&category=${category}`), { tags: { name: "search" } });
  },
  details: () => http.get(`${api}/events/${pick(data.events)}`, { tags: { name: "details" } }),
  booking() {
    // Every virtual user has its own ticket category, except when CATEGORY makes all of them want the same one.
    const category = __ENV.CATEGORY || data.categories[(__VU - 1) % data.categories.length];
    return http.post(`${api}/bookings`, JSON.stringify({ categoryId: category, quantity: 1 }), {
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${data.tokens[(__VU - 1) % data.tokens.length]}`,
        "Idempotency-Key": `${__ENV.RUN}-${__VU}-${__ITER}`,
      },
      tags: { name: "booking" },
      responseCallback: http.expectedStatuses(200, 201, 409),
    });
  },
};

export default function () {
  const r = requests[SCENARIO]();
  if (r.status === 409) {
    rejected.add(1);
    if (r.json("error.code") !== "NOT_ENOUGH_TICKETS") unexpected.add(1);
  }
  if (r.status === 201) booked.add(1);
  if (r.status === 0 || r.status === 429 || r.status >= 500) broken.add(1);
  const cache = r.headers["X-Cache"];
  if (cache === "HIT") { hits.add(1); hitTime.add(r.timings.duration); }
  else if (cache === "MISS") { misses.add(1); missTime.add(r.timings.duration); }
  else if (cache === "BYPASS") bypasses.add(1);
  check(r, { "expected answer": (x) => [200, 201, 409].includes(x.status) });
}

// Printed as one line, so that it survives being read through Session Manager.
export const handleSummary = ({ metrics }) => ({
  stdout: "SUMMARY " + JSON.stringify(Object.fromEntries(Object.entries(metrics).map(([k, m]) => [k, m.values]))) + "\n",
});
