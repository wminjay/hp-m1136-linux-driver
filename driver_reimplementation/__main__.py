"""Run the offline, explicitly synthetic demonstration."""
import json
from .loader import LibraryLoader
from .simulation import InMemoryBackend
from .wdf import WideBuffer, StaticPathServices, build_driver_path


def main():
    backend = InMemoryBackend(['LTKRN15U.DLL','LTTWN15U.DLL'])
    loader = LibraryLoader(backend)
    mask = loader.load_libraries(0x41,0)
    output = WideBuffer(260)
    status = build_driver_path(output,StaticPathServices())
    print(json.dumps({
        'mode':'offline synthetic demonstration; NO DLL loading, installation, USB or network I/O',
        'loader':{'requested_mask':'0x00000041','simulated_reported_mask':f'0x{mask:08x}',
                  'simulated_library_requests':[e[1] for e in backend.events if e[0]=='load'],
                  'simulated_symbol_resolutions':sum(e[0]=='resolve' for e in backend.events)},
        'wdf':{'input_version':[1,9],'input_windows_directory':'C:\\Windows',
               'status':status,'constructed_path':output.text,'file_created':False},
        'not_implemented':['SDK image functions','Windows DLL ABI','WDF installer',
                           'independent print/scan hardware cores'],
    },indent=2))


if __name__=='__main__':
    main()
