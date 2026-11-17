/** 项目统一入口：当前工作区代码，浏览器固定 5173，后台固定 8000。 */
import { startManaged } from './start_daily.mjs';

startManaged({ fixedPorts: true });
