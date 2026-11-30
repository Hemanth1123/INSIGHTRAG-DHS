import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import rehypeHighlight from "rehype-highlight";

const remark = [remarkGfm, remarkMath];
const rehype = [[rehypeKatex, { output: "mathml", maxExpand: 250, maxSize: 12, trust: false }], rehypeHighlight];

export default function RichMarkdown({ children, components }) {
  return <ReactMarkdown remarkPlugins={remark} rehypePlugins={rehype} components={components}>{children}</ReactMarkdown>;
}
