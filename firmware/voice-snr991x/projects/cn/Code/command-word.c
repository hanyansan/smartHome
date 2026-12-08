/**
 * @brief 语音识别事件钩子，语音模块输出识别结果时会调用此函数
 * 
 */
    uint16_t cmd_id=0;
    
    int select_index = -1;
    
    cmd_id = cmd_info_get_command_id(cmd_handle);

    vmup_port_send_char(VMUP_MSG_HEAD_LOW); 
    vmup_port_send_char(VMUP_MSG_HEAD_HIGH);
    vmup_port_send_char(cmd_id);
    vmup_port_send_char(VMUP_MSG_TAIL);

   switch(cmd_id) {
      case 1: //唤醒词 (巴乐巴乐) 被识别
         break;
      case 2: //唤醒词 (冬瓜冬瓜) 被识别
         break;
      case 3: //命令词 (播放音乐) 被识别
         break;
      case 4: //命令词 (停止播放) 被识别
         break;
      case 5: //命令词 (上一曲|上一首) 被识别
         break;
      case 6: //命令词 (增大音量|音量增大) 被识别
SN_SET_VOLUME(SN_GET_VOLUME() + 1);
         break;
      case 7: //命令词 (减小音量|音量减小) 被识别
SN_SET_VOLUME(SN_GET_VOLUME() - 1);
         break;
      case 8: //命令词 (最大音量|音量最大) 被识别
SN_SET_VOLUME(20);
         break;
      case 9: //命令词 (中等音量|音量中等) 被识别
SN_SET_VOLUME(10);
         break;
      case 10: //命令词 (最小音量|音量最小) 被识别
SN_SET_VOLUME(1);
         break;
      case 11: //命令词 (最大亮度) 被识别
         break;
      case 12: //命令词 (最小亮度) 被识别
         break;
   }