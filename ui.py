from readchar import readkey, key

class UI:
    def menu(self, choices: list[str]) -> int:
        cursor_pos: int = 0
        start_list_index: int = 0
        while True:
            for i, choice in enumerate(choices[start_list_index:start_list_index+5]):
                print(f'\033[K{'>' if i == cursor_pos else ' '} {i + start_list_index + 1}) {choice}', flush=True)
            pkey = readkey()
            match pkey:
                case key.DOWN:
                    if cursor_pos == 4 and start_list_index == len(choices) - 5 and len(choices) >= 5:
                        cursor_pos = 0
                        start_list_index = 0
                    elif len(choices) < 5 and cursor_pos >= len(choices) - 1:
                        cursor_pos = 0
                    elif cursor_pos == 4 and start_list_index <= len(choices) - 5:
                        start_list_index += 1
                    else:
                        cursor_pos += 1
                case key.UP:
                    if cursor_pos == 0 and start_list_index == 0 and len(choices) > 5:
                        cursor_pos = 4
                        start_list_index = max(0, len(choices) - 5)
                    elif len(choices) <= 5 and cursor_pos == 0:
                        cursor_pos = len(choices) - 1
                    elif cursor_pos == 0 and start_list_index > 0:
                        start_list_index -= 1
                    else:
                        cursor_pos -= 1
                case key.ENTER:
                    for i in range(min(5, len(choices))):
                        print('\033[1A\033[K', end='', flush=True)
                    print(f'\033[1m\033[2m{choices[start_list_index + cursor_pos]}\033[0m')
                    return start_list_index + cursor_pos
                case key.CTRL_C:
                    raise KeyboardInterrupt
            print(f'\033[{5 if len(choices) >= 5 else len(choices)}A', end='', flush=True)

    def volume(self, initial_volume: int):
        vvolume: int = initial_volume
        print('Use Arrow Up/Down or Plus/Minus to increase/decrease the volume.\nPage Up/Down to increase/decrease the volume by 15.\nBackspace to reset back to 100.')
        print(f'\r\033[KVolume: {vvolume}%', end='', flush=True)
        previous_volume: int = vvolume
        while True:
            if vvolume != previous_volume:
                print(f'\r\033[KVolume: {vvolume}%', end='', flush=True)
            previous_volume: int = vvolume
            pkey = readkey()
            match pkey:
                case key.UP | '+':
                    vvolume += 5
                case key.DOWN | '-':
                    vvolume -= 5
                case key.PAGE_UP:
                    vvolume += 15
                case key.PAGE_DOWN:
                    vvolume -= 15
                case key.END:
                    vvolume = 3276800
                case key.HOME:
                    vvolume = 0
                case key.BACKSPACE:
                    vvolume = 100
                case key.ENTER:
                    for _ in range(3):
                        print('\r\033[1A\033[K', end='', flush=True)
                    if vvolume != initial_volume:
                        print(f'\033[1m\033[2mVolume set to {vvolume}%\033[0m')
                    else:
                        print('\033[1m\033[2mVolume didn\'t change\033[0m')
                    break
                case key.CTRL_C:
                    raise KeyboardInterrupt
            # Better to set it here so at yield you wouldn't get -5 or 3276805.
            vvolume = max(0, vvolume)
            vvolume = min(3276800, vvolume)
            if vvolume != previous_volume:
                yield vvolume


# Used to test UI while staying importable.
if __name__ == '__main__':
    print('This is used for testing the UI system.')
    thing = UI()
    #thing.menu(['aaaaaaaaaaaa', 'b', 'cccccccccccccc', 'd', 'eeeeeeeeeeeeeeeeeeee', 'f', 'ggggggggggggggggggggggg', 'h', 'iiiiiiiiiiiiiiiiiiiiiiiiiiiiii', 'j', 'kkkkkkkkkkkkkkkkkkkkk', 'l'])
    #thing.menu(['aaaaaaaaaaaa', 'b'])
    for vvolume in thing.volume(100):
        print(vvolume)