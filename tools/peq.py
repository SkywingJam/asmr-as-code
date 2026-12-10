"""Apply an Equalizer APO profile. Usage: python -m tools.peq IN.wav PROFILE.txt OUT.wav"""
import argparse
from pathlib import Path
from asmr_as_code import mix, peq
from asmr_as_code.tts import write_wav

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input')
    parser.add_argument('profile')
    parser.add_argument('output')
    args = parser.parse_args()
    write_wav(args.output, mix.SR, peq.apply(mix.load(args.input), Path(args.profile).read_text()))
if __name__ == '__main__':
    main()
