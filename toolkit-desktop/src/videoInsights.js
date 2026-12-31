export function createInsights({ official, local }) {
  function route(ref) {
    if (ref.scope === "account" && /^\d+$/.test(String(ref.id)))
      return official;
    if (
      ref.scope === "local" &&
      typeof ref.id === "string" &&
      /^[0-9a-f-]{36}$/i.test(ref.id)
    )
      return local;
    throw Error("Invalid report scope or ID");
  }
  return {
    async startInsight(input, { mode }) {
      if (!["official", "cyok"].includes(mode))
        throw Error("Unknown execution mode");
      return (mode === "official" ? official : local).start(input);
    },
    async getInsight(ref) {
      return route(ref).get(ref.id);
    },
    async retryInsight(ref, input) {
      return route(ref).retry(ref.id, input);
    },
  };
}
