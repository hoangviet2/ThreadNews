import { Bell, BellOff } from "lucide-react";
import { errorCopy } from "../api/client";
import { useAuth, useFollow } from "../react/hooks";
import { UpgradePrompt } from "./account";
import { Button } from "./primitives";

export function FollowButton({ storyId, articleUrl }: { storyId: string; articleUrl: string }) {
  const { tier } = useAuth();
  const { following, toggle } = useFollow(storyId, articleUrl);
  if (tier === "guest") return <UpgradePrompt compact title="Sign in to follow this story and hear when it moves again" />;
  return (
    <div className="flex flex-col gap-1">
      <Button variant="secondary" loading={toggle.isPending} onClick={() => toggle.mutate()} aria-pressed={following}>
        {following ? <BellOff size={16} aria-hidden /> : <Bell size={16} aria-hidden />}
        {following ? "Following · Unfollow" : "Follow this story"}
      </Button>
      {toggle.isError && <span className="text-center text-xs text-disputed">{errorCopy(toggle.error, tier)}</span>}
    </div>
  );
}
