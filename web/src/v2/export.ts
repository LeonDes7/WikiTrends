import { snapshot } from "../lib/weeklySnapshot";
export function getStaticPaths() {
  return Array.from(snapshot().files, ([file, body]) => ({ params: { file }, props: { body } }));
}
export function GET({ props }: { props: { body: string } }) {
  return new Response(props.body, { headers: { "Content-Type": "application/json" } });
}
