from requests import get, HTTPError, ConnectTimeout, ReadTimeout
from requests.exceptions import ConnectionError
from queue import Queue, Full, Empty
from time import sleep, localtime
import ui
from sys import exit as sysexit

class EndelHTTPError(Exception):
    def __init__(
        self,
        status_code: int,
        message: str
    ):
        super().__init__(message)
        self.code = status_code

def match_status_code(status_code):
    match status_code:
        case 403:
            raise EndelHTTPError(403, '403 Forbidden received, either you\'ve been blocked by Endel, or the API Payload needs fixing now.')
        case 401:
            raise EndelHTTPError(401, 'Unauthorized, might need Endel Account Token now?')
        case 500:
            raise NotImplementedError('Got 500 Internal Server Error, not sure how to respond.')
        case 503:
            raise NotImplementedError('Endel servers are unavailable for the time being, exiting for that reason.')
        case 404:
            raise EndelHTTPError(404, 'Got 404, link is probably invaild or Expired.')
        case _:
            raise RuntimeError(f'Status Code {status_code} not implemented.')
        
# This will become None should it not get used while probing for a AAC decoding method.
aac_decoder_not_found_message = '''No AAC decoding method found. Please install FFmpeg to decode AAC.'''

class Endel:
    def vp(self, text: str = '', up: bool = False):
        if self.verbose:
            if up:
                print('\033[5A\033[1L\033[1A')
            print(f'[Verbose] {text}')
            if up:
                print('\033[5B')

    def __init__(self, verbose: bool = False):
        self.verbose = verbose
        global aac_decoder_not_found_message
        self.segment_index = 0
        # This is used as a buffer so it doesn't spend extra time fetching the audio.
        self.queue = Queue(maxsize=3)
        # Default for the endel website at the home page.
        # This does not mean however that this will help it look like a browser, but rather it is a default mode.
        self.mode = 'focus'
        # There's no point in storing all 1440 URLs if all you need is for example "https://endelcdn.net/v3/soundscapes/focus/a68457a5-d0fc-4125-be6d-7993428dd30f/", then you can just fill in everything else, which is [mode]_[hour]_60s_[segment index padded to have 4 digits].aac
        self.url_template: str = ''
        # The string is only to show what program will be used when requested (unless it's overridden).
        self.audio_decoding_method_used: tuple[int, str] = None
        self.vp('Testing for FFmpeg executable')
        from shutil import which
        from subprocess import run, PIPE, DEVNULL
        if which('ffmpeg'):
            self.vp('FFmpeg found!')
            from os.path import exists, abspath
            path_to_aac = abspath(f'{__file__}/../../test.aac')
            if not exists(path_to_aac):
                raise FileNotFoundError('Test AAC file not found.')
            self.vp('Testing if FFmpeg can successfully decode the AAC')
            # print(path_to_aac)
            # print(exists(path_to_aac))
            temp_ffmpeg_test = run(['ffmpeg', '-hide_banner', '-i', path_to_aac, '-f', 's16le', '-'], stdout=PIPE, stderr=DEVNULL)
            if len(temp_ffmpeg_test.stdout) > 10000:
                self.vp('FFmpeg can decode AAC, FFmpeg will be used to decode AAC')
                self.audio_decoding_method_used = (1, 'FFmpeg')
            else:
                raise RuntimeError(aac_decoder_not_found_message)
        aac_decoder_not_found_message = None

    def download_audio_segment(self) -> bytes | ValueError | RuntimeError | None:
        # In case the request times out.
        retries = 0
        if self.url_template == '':
            raise ValueError('A URL template has not been set yet, please set one.')
        hour = localtime().tm_hour
        while True:
            aac_segment = get(f'{self.url_template}/{self.mode}_{hour}_60s_{self.segment_index:04}.aac', timeout=30, stream=False)
            try:
                aac_segment.raise_for_status()
                break
            except HTTPError:
                try:
                    match_status_code(aac_segment.status_code)
                except EndelHTTPError as err:
                    match err.code:
                        case 429:
                            # Realized that Endel as of 22nd of November 2026 has pretty much no rate limits that could be triggered by a person, 11889 (~11.8 GB since every segment is ~1 MB) requests in 5 minutes on a Google Colab CPU Runtime didn't trigger a 429.
                            # print('Got 429 Too many requests, sleeping 10 seconds.')
                            # if retries > 5:
                            #     raise RuntimeError('You need to wait a while before Endel servers will let this client access the server.')
                            # retries += 1
                            # sleep(10)
                            raise RuntimeError('Got 429 Too Many Requests, what could you have been possibly doing?')
                        case 404:
                            self.get_url_template()
            except ConnectTimeout:
                if retries > 5:
                    raise RuntimeError('Could not get AAC segment in 50 seconds after 5 retries because a connection with the server could not be established.')
                print(f'[WARNING] Timed out while connecting to the server. Retrying in 10 seconds. ({retries}/5)')
                retries += 1
                sleep(10)
            except ReadTimeout:
                if retries > 5:
                    raise RuntimeError('No data was received across 5 retries with a timeout interval of 10 seconds.')
                print(f'Segment could not be fetched in 10 seconds, Retrying in 10 seconds. ({retries}/5)')
                retries += 1
                sleep(10)
            
        self.segment_index += 1
        return aac_segment.content

    def get_url_template(self) -> bool | RuntimeError:
        hour = localtime().tm_hour
        # The 'duration=1' makes Endel Servers list one audio segment URL as all audio files are just assigned to one UUID.
        # When using the Focus Soundscape, the entire 1 minute m3u8 is only 212 bytes long (as per Firefox DevTools).
        # Which makes sense considering that that is like 7 lines, 6 of which are just m3u8 tags. 
        hls_list = get(f'https://app.endel.io/api/pacific?mode={self.mode}&hour={hour}&duration=1')
        try:
            hls_list.raise_for_status()
        except HTTPError:
            try:
                match_status_code(hls_list.status_code)
            except EndelHTTPError as err:
                match err.code:
                    case 429:
                        # TODO: Update line number later once finished.
                        # Endel as of 22nd of November as said in line 90 has no rate limits, 6-7 requests a second on a Colab CPU Runtime on the /api/pacific endpoint did not trigger a 429 running for 5 minutes.
                        raise RuntimeError('Got 429 Too Many Requests, what could you have been possibly doing?')
                    case 404:
                        raise RuntimeError('Endel API mode string is probably incorrect, please update.')

        for bline in hls_list.iter_lines():
            if isinstance(bline, str):
                line = bline
            elif isinstance(bline, bytes):
                line = bline.decode('utf-8')
            if line.startswith('http'):
                self.vp('Got URL Template.')
                self.url_template = line.rsplit('/', 1)[0]
                return True
        return False

class miscandmain:
    def __init__(self):
        from os import getenv
        from threading import Event
        from sounddevice import RawOutputStream
        self.ui = ui.UI()
        self.stop = Event()
        # In case people want verbose stuff for some reason.
        self.endel = Endel(verbose=bool(getenv('VERBOSE')))
        # Upsampling technically has no use, but surely there must be a reason why Endel provides 48kHz audio segments.
        self.speaker = RawOutputStream(samplerate=48000, channels=2, dtype='int16')
        self.paused: bool = False
        self.volume = 100

    # CPU intensive function when fetching audio.
    def audio_fetcher(self):
        while not self.stop.is_set():
            if not self.endel.queue.full():
                # Using or leaves the program stuck at the first audio segment all because it's paused.
                while self.paused and self.endel.queue.qsize() > 0:
                    if self.stop.is_set():
                        break
                    sleep(1)
                try:
                    aac_data = self.endel.download_audio_segment()
                except ValueError:
                    self.endel.vp('A URL template has not been set, this error is harmless unless the program is stuck for longer than usual.', True)
                while True:
                    try:
                        self.endel.queue.put(aac_data, timeout=0.1)
                        self.endel.vp('Put AAC data in queue.', True)
                        break
                    except Full:
                        sleep(4.9)
            else:
                # This stops the quite heavy CPU usage (this function without this sleep takes a lot more CPU than it should.)
                sleep(0.5)

    def audio_player(self):
        from sys import byteorder
        # be = big-endian
        be = byteorder != 'little'
        from array import array
        self.speaker.start()
        while not self.stop.is_set():
            try:
                aac_segment = self.endel.queue.get(timeout=0.1)
                self.endel.vp('Got AAC data.', True)
                self.endel.queue.task_done()
            except Empty:
                if self.stop.is_set():
                    self.speaker.stop()
                    break
                continue

            pcm_array = array('h')
            from subprocess import run, PIPE
            pcm_bytes = run(['ffmpeg', '-hide_banner', '-v', 'warning', '-i', '-', '-ar', '48k', '-ac', '2', '-f', 's16le', '-'], input=aac_segment, stdout=PIPE)
            self.endel.vp('Decoded AAC data.', True)
            for i in range(0, len(pcm_bytes.stdout), 1024):
                gain = self.volume / 100
                if self.paused:
                    while self.paused and not self.stop.is_set():
                        sleep(0.1)
                if self.stop.is_set():
                    break
                pcm_array.clear()
                pcm_array.frombytes(pcm_bytes.stdout[i:i+1024])
                if gain != 1.0:
                    # With the help of AI, it suggested i do this to avoid problems on big-endian CPUs.
                    if be:
                        pcm_array.byteswap()
                    for j in range(len(pcm_array)):
                        v = int(pcm_array[j] * gain)
                        if v > 32767:
                            v = 32767
                        elif v < -32768:
                            v = -32768
                        pcm_array[j] = v
                    if be:
                        pcm_array.byteswap()
                modified_pcm_bytes = pcm_array.tobytes()
                underflowed = self.speaker.write(modified_pcm_bytes)
                if underflowed:
                    self.endel.vp('Output stream underflowed.', True)

    def main_ui(self):
        from threading import Thread
        while True:
            self.stop.clear()
            success = self.endel.get_url_template()
            if not success:
                raise RuntimeError('URL Template Fetch no success.')
            threads = [Thread(target=self.audio_fetcher), Thread(target=self.audio_player)]
            for thread in threads:
                thread.start()
            print('Waiting for first audio segment... ', end='', flush=True)
            while not self.endel.queue.qsize() > 0:
                pass
            print('done')
            while not self.stop.is_set():
                try:
                    chosen = self.ui.menu(['Play' if self.paused else 'Pause', 'Regenerate', 'Set Volume', 'Change Soundscape', 'Exit', 'Show Stats'])
                except KeyboardInterrupt:
                    # Just trigger a cleanup
                    chosen = 4
                match chosen:
                    case 0:
                        self.paused = not self.paused
                    case 1:
                        previous_volume = self.volume
                        while self.volume != 0:
                            self.volume -= previous_volume / 100
                            self.volume = max(0, self.volume)
                            sleep(0.01)
                        self.stop.set()
                        self.endel.segment_index = 0
                        self.endel.url_template = ''
                        for thread in threads:
                            self.endel.vp(thread)
                            thread.join()
                        # Might at one point need != 0 if that gets changed for some stupid reason.
                        while self.endel.queue.qsize():
                            self.endel.queue.get()
                            self.endel.queue.task_done()
                        self.volume = previous_volume
                        previous_volume = thread = None
                    case 2:
                        try:
                            for self.volume in self.ui.volume(self.volume):
                                pass
                        except KeyboardInterrupt:
                            pass
                    case 3:
                        api_modes = ['focus', 'relax', 'sleep', '8d_voice', 'noise_tune', 'natural_tune', 'spatial_orbit', 'sleep_rain', 'jamesblake', 'sound_control', 'wintersleep', 'study', 'recovery', 'plastikman', 'grimes', 'alanwatts']
                        try:
                            index = self.ui.menu(['Focus', 'Relax', 'Sleep', '8D Odyssey', 'Colored Noise', 'Nature Elements', 'Spatial Orbit', 'Rainy Outside', 'Wind Down', 'Dynamic Focus', 'Hibernation', 'Study', 'Recovery', 'Deeper Focus', 'AI Lullaby', 'Wibbly Wisdom'])
                        except KeyboardInterrupt:
                            continue
                        self.endel.mode = api_modes[index]
                        previous_volume = self.volume
                        while self.volume != 0:
                            self.volume -= previous_volume / 100
                            self.volume = max(0, self.volume)
                            sleep(0.01)
                        self.stop.set()
                        for thread in threads:
                            self.endel.vp(thread)
                            thread.join()
                        self.endel.url_template = ''
                        self.endel.segment_index = 0
                        while self.endel.queue.qsize():
                            self.endel.queue.get()
                            self.endel.queue.task_done()
                        self.volume = previous_volume
                        previous_volume = thread = None

                    case 4:
                        print('Cleaning up...')
                        self.paused = False
                        self.stop.set()
                        for thread in threads:
                            self.endel.vp(thread)
                            thread.join()
                        self.endel = self.ui = self.speaker = None
                        sysexit(0)
                    case 5:
                        print(f'\033[1m\033[2mSegment Index:\033[0m {self.endel.segment_index}\n\033[1m\033[2mCurrent Decoder:\033[0m {self.endel.audio_decoding_method_used[1]}\n\033[1m\033[2mCurrent Soundscape (API name):\033[0m {self.endel.mode}\n\033[1m\033[2mURL template:\033[0m {self.endel.url_template}\n\033[1m\033[2mSegments in queue:\033[0m {self.endel.queue.qsize()}')
                    

        

main = miscandmain()
main.main_ui()





        

