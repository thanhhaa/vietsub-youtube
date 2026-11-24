// Entry của Worker: đóng gói dashboard.html của server (module Text, rule trong wrangler.jsonc)
// để chỉ có một bản HTML (D91). Đổi dashboard.html thì deploy lại Worker.
import dashboardHtml from "../../server/vietsub/static/dashboard.html";
import { createWorker } from "./worker.js";

export default createWorker(dashboardHtml);
