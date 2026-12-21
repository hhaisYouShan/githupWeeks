import { useEffect } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { State } from "../../shared/WeeklyUI";
import { requestError, weeklyBoard } from "../../services/weeklyBoard";
import { CurrentCollection } from "./CurrentCollection";

export function CurrentCollectionSection({displayedSnapshot}:{displayedSnapshot?:string}) {
  const client = useQueryClient();
  const overview = useQuery({
    queryKey: ["collection", "overview"],
    queryFn: async ({ signal }) => (await weeklyBoard.overview(signal)).data,
    refetchInterval: 5000,
  });
  const ready = !!overview.data;
  const period = overview.data?.current_period;
  const metadata = overview.data?.metadata;
  useEffect(() => {
    if (!ready) return;
    void client.invalidateQueries({ queryKey: ["repositories", "weekly"] });
    void client.invalidateQueries({ queryKey: ["archive"] });
  }, [client, ready, period?.id, period?.snapshot_id, metadata?.succeeded, metadata?.partial, metadata?.failed]);

  if (overview.isPending) return <State kind="loading" title="加载采集状态" />;
  if (overview.isError)
    return (
      <State
        kind="error"
        title={requestError(overview.error)}
        retry={() => void overview.refetch()}
      />
    );
  if (displayedSnapshot && period?.snapshot_id === displayedSnapshot && !overview.data.active_collection && period.next_retry_at == null) return null;
  return <CurrentCollection overview={overview.data} management={false} />;
}
