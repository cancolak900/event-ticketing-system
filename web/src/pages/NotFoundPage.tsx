import { ButtonLink, Empty, useTitle } from "../components/ui";

export function NotFoundPage({ crashed }: { crashed?: boolean }) {
  useTitle(crashed ? "Something went wrong" : "Page not found");
  return (
    <div className="page">
      <Empty title={crashed ? "Something went wrong" : "No seat at this address"}
        action={<><ButtonLink to="/events" reloadDocument={crashed}>Find events</ButtonLink><ButtonLink to="/" kind="outline" reloadDocument={crashed}>Home</ButtonLink></>}>
        {crashed ? "The page stopped working. Reload it or start again from the home page." : "The page you are looking for does not exist or has moved."}
      </Empty>
    </div>
  );
}
