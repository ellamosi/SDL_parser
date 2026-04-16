import os
import re


_ADA_RESERVED_WORDS = {
    "abort",
    "abs",
    "abstract",
    "accept",
    "access",
    "aliased",
    "all",
    "and",
    "array",
    "at",
    "begin",
    "body",
    "case",
    "constant",
    "declare",
    "delay",
    "delta",
    "digits",
    "do",
    "else",
    "elsif",
    "end",
    "entry",
    "exception",
    "exit",
    "for",
    "function",
    "generic",
    "goto",
    "if",
    "in",
    "interface",
    "is",
    "limited",
    "loop",
    "mod",
    "new",
    "not",
    "null",
    "of",
    "or",
    "others",
    "out",
    "overriding",
    "package",
    "pragma",
    "private",
    "procedure",
    "protected",
    "raise",
    "range",
    "record",
    "rem",
    "renames",
    "requeue",
    "return",
    "reverse",
    "select",
    "separate",
    "some",
    "subtype",
    "synchronized",
    "tagged",
    "task",
    "terminate",
    "then",
    "type",
    "until",
    "use",
    "when",
    "while",
    "with",
    "xor",
}


ADA_CONFIG = {
    "header_packages": {
        "SDL_assert.h": "SDL.Raw.Assert",
        "SDL_asyncio.h": "SDL.Raw.AsyncIO",
        "SDL_atomic.h": "SDL.Raw.Atomic",
        "SDL_clipboard.h": "SDL.Raw.Clipboard",
        "SDL_events.h": "SDL.Raw.Events",
        "SDL_filesystem.h": "SDL.Raw.Filesystem",
        "SDL_gpu.h": "SDL.Raw.GPU",
        "SDL_init.h": "SDL.Raw.Init",
        "SDL_iostream.h": "SDL.Raw.IOStream",
        "SDL_locale.h": "SDL.Raw.Locale",
        "SDL_main.h": "SDL.Raw.Main",
        "SDL_misc.h": "SDL.Raw.Misc",
        "SDL_mutex.h": "SDL.Raw.Mutex",
        "SDL_process.h": "SDL.Raw.Process",
        "SDL_properties.h": "SDL.Raw.Properties",
        "SDL_render.h": "SDL.Raw.Render",
        "SDL_storage.h": "SDL.Raw.Storage",
        "SDL_surface.h": "SDL.Raw.Surface",
        "SDL_system.h": "SDL.Raw.System",
        "SDL_thread.h": "SDL.Raw.Thread",
        "SDL_time.h": "SDL.Raw.Time",
        "SDL_utf8.h": "SDL.Raw.UTF_8",
        "SDL_video.h": "SDL.Raw.Video",
    },
    "support_headers": {
        "SDL_begin_code.h",
        "SDL_bits.h",
        "SDL_close_code.h",
        "SDL_endian.h",
        "SDL_intrin.h",
        "SDL_oldnames.h",
        "SDL_platform_defines.h",
        "SDL_stdinc.h",
    },
    "deferred_headers": {
    },
    "deferred_header_classifications": {
    },
    "opaque_pointer_reuse": {
        "SDL_IOStream": "SDL.C_Pointers.IO_Stream_Pointer",
    },
    "symbol_overrides": {
        "SDL_AssertionHandler": {
            "default_param_mode": "",
            "arg_names": {
                "userdata": "User_Data",
            },
            "arg_overrides": {
                "data": "Assert_Data_Access",
            },
        },
        "SDL_ReportAssertion": {
            "default_param_mode": "",
            "arg_names": {
                "func": "Function_Name",
                "file": "File_Name",
            },
            "arg_overrides": {
                "Data": "Mutable_Assert_Data_Access",
                "Function_Name": "CS.chars_ptr",
                "File_Name": "CS.chars_ptr",
            },
        },
        "SDL_SetAssertionHandler": {
            "arg_names": {
                "userdata": "User_Data",
            },
        },
        "SDL_GetAssertionHandler": {
            "arg_names": {
                "puserdata": "User_Data",
            },
        },
        "SDL_GetAssertionReport": {
            "return_override": "Assert_Data_Access",
        },
        "SDL_GetAsyncIOSize": {
            "arg_names": {
                "asyncio": "Self",
            },
            "return_override": "Signed_Sizes",
        },
        "SDL_ReadAsyncIO": {
            "arg_names": {
                "asyncio": "Self",
                "ptr": "Buffer",
                "userdata": "User_Data",
            },
            "arg_overrides": {
                "Offset": "Offsets",
                "Size": "Sizes",
                "Queue": "Queue_Access",
            },
        },
        "SDL_WriteAsyncIO": {
            "arg_names": {
                "asyncio": "Self",
                "ptr": "Buffer",
                "userdata": "User_Data",
            },
            "arg_overrides": {
                "Offset": "Offsets",
                "Size": "Sizes",
                "Queue": "Queue_Access",
            },
        },
        "SDL_CloseAsyncIO": {
            "arg_names": {
                "asyncio": "Self",
                "userdata": "User_Data",
            },
            "arg_overrides": {
                "Queue": "Queue_Access",
            },
        },
        "SDL_CreateAsyncIOQueue": {
            "return_override": "Queue_Access",
        },
        "SDL_DestroyAsyncIOQueue": {
            "arg_names": {
                "queue": "Self",
            },
            "arg_overrides": {
                "Self": "Queue_Access",
            },
        },
        "SDL_GetAsyncIOResult": {
            "arg_names": {
                "queue": "Self",
                "outcome": "Item",
            },
            "arg_overrides": {
                "Self": "Queue_Access",
                "Item": "access Outcome",
            },
        },
        "SDL_WaitAsyncIOResult": {
            "arg_names": {
                "queue": "Self",
                "outcome": "Item",
                "timeoutMS": "Timeout_MS",
            },
            "arg_overrides": {
                "Self": "Queue_Access",
                "Item": "access Outcome",
                "Timeout_MS": "Timeout_Milliseconds",
            },
        },
        "SDL_SignalAsyncIOQueue": {
            "arg_names": {
                "queue": "Self",
            },
            "arg_overrides": {
                "Self": "Queue_Access",
            },
        },
        "SDL_LoadFileAsync": {
            "arg_names": {
                "userdata": "User_Data",
            },
            "arg_overrides": {
                "Queue": "Queue_Access",
            },
        },
        "SDL_RunApp": {
            "arg_names": {
                "argc": "ArgC",
                "argv": "ArgV",
                "mainFunction": "Main",
                "reserved": "Reserved",
            },
            "arg_overrides": {"ArgV": "System.Address"},
        },
        "SDL_EnterAppMainCallbacks": {
            "arg_names": {
                "argc": "ArgC",
                "argv": "ArgV",
                "appinit": "App_Init",
                "appiter": "App_Iter",
                "appevent": "App_Event",
                "appquit": "App_Quit",
            },
            "arg_overrides": {"ArgV": "System.Address"},
        },
        "SDL_RegisterApp": {
            "arg_names": {
                "name": "Name",
                "style": "Style",
                "hInst": "Instance",
            },
            "arg_overrides": {
                "Name": "CS.chars_ptr",
                "Style": "Window_Class_Styles",
            },
        },
        "SDL_AppInit": {
            "arg_names": {
                "appstate": "App_State",
                "argc": "ArgC",
                "argv": "ArgV",
            }
        },
        "SDL_AppIterate": {"arg_names": {"appstate": "App_State"}},
        "SDL_AppEvent": {
            "arg_names": {
                "appstate": "App_State",
                "event": "Event",
            }
        },
        "SDL_AppQuit": {
            "arg_names": {
                "appstate": "App_State",
                "result": "Result",
            }
        },
        "SDL_main": {
            "arg_names": {
                "argc": "ArgC",
                "argv": "ArgV",
            }
        },
        "SDL_main_func": {
            "arg_names": {
                "argc": "ArgC",
                "argv": "ArgV",
            }
        },
        "SDL_CleanupPropertyCallback": {
            "arg_names": {
                "userdata": "User_Data",
                "value": "Value",
            }
        },
        "SDL_EnumeratePropertiesCallback": {
            "arg_names": {
                "userdata": "User_Data",
                "props": "Props",
                "name": "Name",
            }
        },
        "SDL_SetPointerPropertyWithCleanup": {
            "arg_names": {
                "props": "Props",
                "name": "Name",
                "value": "Value",
                "cleanup": "Cleanup",
                "userdata": "User_Data",
            }
        },
        "SDL_EnumerateProperties": {
            "arg_names": {
                "props": "Props",
                "callback": "Callback",
                "userdata": "User_Data",
            }
        },
        "SDL_GetPreferredLocales": {
            "arg_names": {
                "count": "Count",
            },
            "return_override": "Locale_Access_Pointers.Pointer",
        },
        "SDL_CopyProperties": {
            "arg_names": {
                "src": "Source",
                "dst": "Destination",
            }
        },
        "SDL_SetStringProperty": {"arg_overrides": {"Value": "CS.chars_ptr"}},
        "SDL_GetStringProperty": {"arg_overrides": {"Default_Value": "CS.chars_ptr"}},
        "SDL_GetPointerProperty": {
            "arg_names": {
                "props": "Props",
                "name": "Name",
                "default_value": "Default",
            }
        },
        "SDL_GetStringProperty": {
            "arg_names": {
                "props": "Props",
                "name": "Name",
                "default_value": "Default",
            },
            "arg_overrides": {"Default": "CS.chars_ptr"},
        },
        "SDL_GetNumberProperty": {
            "arg_names": {
                "props": "Props",
                "name": "Name",
                "default_value": "Default",
            }
        },
        "SDL_GetFloatProperty": {
            "arg_names": {
                "props": "Props",
                "name": "Name",
                "default_value": "Default",
            }
        },
        "SDL_GetBooleanProperty": {
            "arg_names": {
                "props": "Props",
                "name": "Name",
                "default_value": "Default",
            }
        },
        "SDL_ReadProcess": {
            "arg_names": {
                "process": "Self",
                "datasize": "Data_Size",
                "exitcode": "Exit_Code",
            }
        },
        "SDL_GetProcessProperties": {"arg_names": {"process": "Self"}},
        "SDL_GetProcessInput": {"arg_names": {"process": "Self"}},
        "SDL_GetProcessOutput": {"arg_names": {"process": "Self"}},
        "SDL_KillProcess": {"arg_names": {"process": "Self", "force": "Force"}},
        "SDL_WaitProcess": {
            "arg_names": {
                "process": "Self",
                "block": "Block",
                "exitcode": "Exit_Code",
            }
        },
        "SDL_DestroyProcess": {"arg_names": {"process": "Self"}},
        "SDL_GetDateTimeLocalePreferences": {
            "arg_names": {
                "dateFormat": "Date_Format",
                "timeFormat": "Time_Format",
            }
        },
        "SDL_TimeToDateTime": {
            "arg_names": {
                "ticks": "Ticks",
                "dt": "DT",
                "localTime": "Local_Time",
            }
        },
        "SDL_DateTimeToTime": {
            "arg_names": {
                "dt": "DT",
                "ticks": "Ticks",
            }
        },
        "SDL_TimeToWindows": {
            "arg_names": {
                "ticks": "Ticks",
                "dwLowDateTime": "Low_Date_Time",
                "dwHighDateTime": "High_Date_Time",
            }
        },
        "SDL_TimeFromWindows": {
            "arg_names": {
                "dwLowDateTime": "Low_Date_Time",
                "dwHighDateTime": "High_Date_Time",
            }
        },
        "SDL_GetAtomicInt": {
            "arg_overrides": {
                "a": "access constant Atomic_Int",
            },
        },
        "SDL_GetAtomicU32": {
            "arg_overrides": {
                "a": "access constant Atomic_U32",
            },
        },
        "SDL_GetAtomicPointer": {
            "arg_overrides": {
                "a": "access constant System.Address",
            },
        },
        "SDL_OpenURL": {
            "arg_names": {
                "url": "URL",
            },
            "arg_overrides": {
                "url": "CS.chars_ptr",
            },
        },
    },
    "symbol_ada_names": {
        "SDL_AssertState": "Assert_States",
        "SDL_AsyncIOQueue": "Queue",
        "SDL_AsyncIOTaskType": "Task_Types",
        "SDL_AsyncIOResult": "Results",
        "SDL_AsyncIOOutcome": "Outcome",
        "SDL_AppResult": "App_Results",
        "SDL_AppInit_func": "App_Init_Callback",
        "SDL_AppIterate_func": "App_Iterate_Callback",
        "SDL_AppEvent_func": "App_Event_Callback",
        "SDL_AppQuit_func": "App_Quit_Callback",
        "SDL_main_func": "Main_Function",
        "SDL_PropertiesID": "ID",
        "SDL_PropertyType": "Property_Types",
        "SDL_CleanupPropertyCallback": "Cleanup_Callback",
        "SDL_EnumeratePropertiesCallback": "Enumerate_Callback",
        "SDL_ProcessIO": "Process_IO",
        "SDL_Delay": "Wait_Delay",
        "SDL_DateFormat": "Date_Formats",
        "SDL_TimeFormat": "Time_Formats",
        "SDL_DateTime": "Date_Time",
        "SDL_AtomicU32": "Atomic_U32",
        "SDL_CompareAndSwapAtomicU32": "Compare_And_Swap_Atomic_U32",
        "SDL_SetAtomicU32": "Set_Atomic_U32",
        "SDL_GetAtomicU32": "Get_Atomic_U32",
        "SDL_AddAtomicU32": "Add_Atomic_U32",
        "SDL_OpenURL": "Open_URL",
        "SDL_GLContextResetNotification": "Gl_Context_Reset_Notifications",
        "SDL_RWLock": "RW_Lock",
        "SDL_CreateRWLock": "Create_RW_Lock",
        "SDL_LockRWLockForReading": "Lock_RW_Lock_For_Reading",
        "SDL_LockRWLockForWriting": "Lock_RW_Lock_For_Writing",
        "SDL_TryLockRWLockForReading": "Try_Lock_RW_Lock_For_Reading",
        "SDL_TryLockRWLockForWriting": "Try_Lock_RW_Lock_For_Writing",
        "SDL_UnlockRWLock": "Unlock_RW_Lock",
        "SDL_DestroyRWLock": "Destroy_RW_Lock",
        "SDL_HAPTIC_CONSTANT": "Haptic_Constant_Flag",
        "SDL_HAPTIC_RAMP": "Haptic_Ramp_Flag",
        "SDL_HAPTIC_CUSTOM": "Haptic_Custom_Flag",
    },
    "reserved_identifier_replacements": {
        "constant": "Constant_Value",
        "delay": "Delay_Value",
        "end": "End_Value",
        "entry": "Item",
        "function": "Function_Name",
        "range": "Range_Value",
        "type": "Kind",
    },
    "enum_literal_names": {
        "SDL_AssertState": {
            "SDL_ASSERTION_RETRY": "Retry_Assertion",
            "SDL_ASSERTION_BREAK": "Break_Assertion",
            "SDL_ASSERTION_ABORT": "Abort_Assertion",
            "SDL_ASSERTION_IGNORE": "Ignore_Assertion",
            "SDL_ASSERTION_ALWAYS_IGNORE": "Always_Ignore_Assertion",
        },
        "SDL_AsyncIOTaskType": {
            "SDL_ASYNCIO_TASK_READ": "Read_Task",
            "SDL_ASYNCIO_TASK_WRITE": "Write_Task",
            "SDL_ASYNCIO_TASK_CLOSE": "Close_Task",
        },
        "SDL_AsyncIOResult": {
            "SDL_ASYNCIO_COMPLETE": "Complete",
            "SDL_ASYNCIO_FAILURE": "Failure",
            "SDL_ASYNCIO_CANCELED": "Canceled",
        },
        "SDL_AppResult": {
            "SDL_APP_CONTINUE": "App_Continue",
            "SDL_APP_SUCCESS": "App_Success",
            "SDL_APP_FAILURE": "App_Failure",
        },
        "SDL_DateFormat": {
            "SDL_DATE_FORMAT_YYYYMMDD": "Year_Month_Day",
            "SDL_DATE_FORMAT_DDMMYYYY": "Day_Month_Year",
            "SDL_DATE_FORMAT_MMDDYYYY": "Month_Day_Year",
        },
        "SDL_TimeFormat": {
            "SDL_TIME_FORMAT_24HR": "Twenty_Four_Hour",
            "SDL_TIME_FORMAT_12HR": "Twelve_Hour",
        },
        "SDL_ProcessIO": {
            "SDL_PROCESS_STDIO_INHERITED": "Inherited",
            "SDL_PROCESS_STDIO_NULL": "Null_Device",
            "SDL_PROCESS_STDIO_APP": "Application",
            "SDL_PROCESS_STDIO_REDIRECT": "Redirect",
        },
        "SDL_PropertyType": {
            "SDL_PROPERTY_TYPE_INVALID": "Invalid_Type",
            "SDL_PROPERTY_TYPE_POINTER": "Pointer_Type",
            "SDL_PROPERTY_TYPE_STRING": "String_Type",
            "SDL_PROPERTY_TYPE_NUMBER": "Number_Type",
            "SDL_PROPERTY_TYPE_FLOAT": "Float_Type",
            "SDL_PROPERTY_TYPE_BOOLEAN": "Boolean_Type",
        },
    },
    "property_ada_names": {
        "SDL_PROP_NAME_STRING": "Name_Property",
        "SDL_PROP_PROCESS_CREATE_ARGS_POINTER": "Process_Create_Args_Property",
        "SDL_PROP_PROCESS_CREATE_ENVIRONMENT_POINTER": "Process_Create_Environment_Property",
        "SDL_PROP_PROCESS_CREATE_WORKING_DIRECTORY_STRING": "Process_Create_Working_Directory_Property",
        "SDL_PROP_PROCESS_CREATE_STDIN_NUMBER": "Process_Create_Stdin_Property",
        "SDL_PROP_PROCESS_CREATE_STDIN_POINTER": "Process_Create_Stdin_Source_Property",
        "SDL_PROP_PROCESS_CREATE_STDOUT_NUMBER": "Process_Create_Stdout_Property",
        "SDL_PROP_PROCESS_CREATE_STDOUT_POINTER": "Process_Create_Stdout_Source_Property",
        "SDL_PROP_PROCESS_CREATE_STDERR_NUMBER": "Process_Create_Stderr_Property",
        "SDL_PROP_PROCESS_CREATE_STDERR_POINTER": "Process_Create_Stderr_Source_Property",
        "SDL_PROP_PROCESS_CREATE_STDERR_TO_STDOUT_BOOLEAN": "Process_Create_Stderr_To_Stdout_Property",
        "SDL_PROP_PROCESS_CREATE_BACKGROUND_BOOLEAN": "Process_Create_Background_Property",
        "SDL_PROP_PROCESS_CREATE_CMDLINE_STRING": "Process_Create_Command_Line_Property",
        "SDL_PROP_PROCESS_PID_NUMBER": "Process_PID_Property",
        "SDL_PROP_PROCESS_STDIN_POINTER": "Process_Stdin_Property",
        "SDL_PROP_PROCESS_STDOUT_POINTER": "Process_Stdout_Property",
        "SDL_PROP_PROCESS_STDERR_POINTER": "Process_Stderr_Property",
        "SDL_PROP_PROCESS_BACKGROUND_BOOLEAN": "Process_Background_Property",
    },
    "ignored_symbols": {
        "__debugbreak",
        "SDL_TriggerBreakpoint",
        "SDL_FUNCTION",
        "SDL_FILE",
        "SDL_ASSERT_FILE",
        "SDL_LINE",
        "SDL_NULL_WHILE_LOOP_CONDITION",
        "SDL_disabled_assert",
        "SDL_assert",
        "SDL_assert_release",
        "SDL_assert_paranoid",
        "SDL_assert_always",
        "SDL_PS2_SKIP_IOP_RESET",
        "main",
        "SDL_AppInit",
        "SDL_AppIterate",
        "SDL_AppEvent",
        "SDL_AppQuit",
        "SDL_main",
    },
    "package_scalar_aliases": {
        "SDL.Raw.Properties": {
            "Sint64": "Numbers",
            "float": "Floats",
        },
        "SDL.Raw.Time": {
            "SDL_Time": "Times",
        },
    },
    "package_prelude_declarations": {
        "SDL.Raw.Main": [
            "subtype Window_Class_Styles is Interfaces.Unsigned_32;",
        ],
        "SDL.Raw.Time": [
            "subtype Times is Interfaces.Integer_64;",
        ],
    },
    "symbol_templates": {
        "SDL_PropertiesID": [
            "subtype {name} is {type};",
            "",
            "No_Properties : constant {name} := 0;",
            "subtype Numbers is Interfaces.Integer_64;",
            "subtype Floats is C.C_float;",
        ],
        "SDL_TOUCH_MOUSEID": [
            "{name} : constant SDL.Raw.Mouse.Mouse_Id := SDL.Raw.Mouse.Mouse_Id'Last;",
        ],
        "SDL_MOUSE_TOUCHID": [
            "{name} : constant Touch_Id := Touch_Id'Last;",
        ],
    },
    "support_symbol_classifications": {
        "SDL_malloc": "memory_allocator",
        "SDL_calloc": "memory_allocator",
        "SDL_realloc": "memory_allocator",
        "SDL_free": "memory_allocator",
        "SDL_aligned_alloc": "memory_allocator",
        "SDL_aligned_free": "memory_allocator",
        "SDL_malloc_func": "memory_callback",
        "SDL_calloc_func": "memory_callback",
        "SDL_realloc_func": "memory_callback",
        "SDL_free_func": "memory_callback",
        "SDL_GetOriginalMemoryFunctions": "memory_management_api",
        "SDL_GetMemoryFunctions": "memory_management_api",
        "SDL_SetMemoryFunctions": "memory_management_api",
        "SDL_GetNumAllocations": "memory_management_api",
    },
    "support_type_overrides": {
        "SDL_FunctionPointer": "System.Address",
        "va_list": "System.Address",
    },
    "package_declarations_after_symbol": {
        "SDL.Raw.Assert": {
            "SDL_AssertState": [
                "type Assert_Data;",
                "type Assert_Data_Access is access constant Assert_Data with",
                "  Convention => C;",
                "type Mutable_Assert_Data_Access is access all Assert_Data with",
                "  Convention => C;",
            ],
        },
        "SDL.Raw.AsyncIO": {
            "SDL_AsyncIOQueue": [
                "subtype Offsets is Interfaces.Unsigned_64;",
                "subtype Sizes is Interfaces.Unsigned_64;",
                "subtype Signed_Sizes is Interfaces.Integer_64;",
                "subtype Timeout_Milliseconds is Interfaces.Integer_32;",
                "Infinite_Timeout : constant Timeout_Milliseconds :=",
                "  Timeout_Milliseconds (-1);",
            ],
        },
        "SDL.Raw.Locale": {
            "SDL_Locale": [
                "type Locale_Access is access all Locale with",
                "  Convention => C;",
                "type Locale_Access_Array is",
                "  array (C.ptrdiff_t range <>) of aliased Locale_Access",
                "with Convention => C;",
                "package Locale_Access_Pointers is new Interfaces.C.Pointers",
                "  (Index              => C.ptrdiff_t,",
                "   Element            => Locale_Access,",
                "   Element_Array      => Locale_Access_Array,",
                "   Default_Terminator => null);",
            ],
        },
    },
    "package_required_withs": {
        "SDL.Raw.AsyncIO": ["Interfaces"],
        "SDL.Raw.Assert": ["Interfaces.C.Strings"],
        "SDL.Raw.Main": ["Interfaces"],
        "SDL.Raw.Locale": ["Interfaces.C.Pointers", "Interfaces.C.Strings"],
        "SDL.Raw.Touch": ["SDL.Raw.Mouse"],
    },
    "package_renames": {
        "SDL.Raw.Assert": [
            "package C renames Interfaces.C;",
            "package CS renames Interfaces.C.Strings;",
        ],
    },
    "member_name_overrides": {
        "SDL_AsyncIOOutcome": {
            "asyncio": "Async_IO_Handle",
            "type": "Task_Type",
            "userdata": "User_Data",
        },
        "SDL_AssertData": {
            "always_ignore": "Always_Ignore",
            "trigger_count": "Trigger_Count",
            "condition": "Condition",
            "filename": "Filename",
            "linenum": "Line_Number",
            "function": "Function_Name",
            "next": "Next",
        },
    },
    "member_default_overrides": {
        "SDL_AsyncIOOutcome": {
            "asyncio": "null",
            "type": "Read_Task",
            "result": "Complete",
            "buffer": "System.Null_Address",
            "offset": "0",
            "bytes_requested": "0",
            "bytes_transferred": "0",
            "userdata": "System.Null_Address",
        },
    },
    "member_type_overrides": {
        "SDL_AsyncIOOutcome": {
            "type": "Task_Types",
            "result": "Results",
            "offset": "Offsets",
            "bytes_requested": "Sizes",
            "bytes_transferred": "Sizes",
        },
        "SDL_AssertData": {
            "always_ignore": "Interfaces.C.Extensions.bool",
            "condition": "CS.chars_ptr",
            "filename": "CS.chars_ptr",
            "function": "CS.chars_ptr",
            "next": "Assert_Data_Access",
        },
        "SDL_InitState": {
            "status": "aliased SDL.Raw.Atomic.Atomic_Int",
        },
        "SDL_Locale": {
            "language": "CS.chars_ptr",
            "country": "CS.chars_ptr",
        },
    },
    "package_symbol_order": {
        "SDL.Raw.Assert": [
            "SDL_AssertState",
            "SDL_AssertData",
            "SDL_AssertionHandler",
            "SDL_ReportAssertion",
            "SDL_SetAssertionHandler",
            "SDL_GetDefaultAssertionHandler",
            "SDL_GetAssertionHandler",
            "SDL_GetAssertionReport",
            "SDL_ResetAssertionReport",
        ],
        "SDL.Raw.AsyncIO": [
            "SDL_AsyncIO",
            "SDL_AsyncIOQueue",
            "SDL_AsyncIOTaskType",
            "SDL_AsyncIOResult",
            "SDL_AsyncIOOutcome",
            "SDL_AsyncIOFromFile",
            "SDL_GetAsyncIOSize",
            "SDL_ReadAsyncIO",
            "SDL_WriteAsyncIO",
            "SDL_CloseAsyncIO",
            "SDL_CreateAsyncIOQueue",
            "SDL_DestroyAsyncIOQueue",
            "SDL_GetAsyncIOResult",
            "SDL_WaitAsyncIOResult",
            "SDL_SignalAsyncIOQueue",
            "SDL_LoadFileAsync",
        ],
        "SDL.Raw.Main": [
            "SDL_main_func",
            "SDL_SetMainReady",
            "SDL_RunApp",
            "SDL_EnterAppMainCallbacks",
            "SDL_RegisterApp",
            "SDL_UnregisterApp",
            "SDL_GDKSuspendComplete",
        ],
        "SDL.Raw.Properties": [
            "SDL_PropertiesID",
            "SDL_PropertyType",
            "SDL_CleanupPropertyCallback",
            "SDL_EnumeratePropertiesCallback",
            "SDL_PROP_NAME_STRING",
            "SDL_GetGlobalProperties",
            "SDL_CreateProperties",
            "SDL_CopyProperties",
            "SDL_LockProperties",
            "SDL_UnlockProperties",
            "SDL_SetPointerPropertyWithCleanup",
            "SDL_SetPointerProperty",
            "SDL_SetStringProperty",
            "SDL_SetNumberProperty",
            "SDL_SetFloatProperty",
            "SDL_SetBooleanProperty",
            "SDL_HasProperty",
            "SDL_GetPropertyType",
            "SDL_GetPointerProperty",
            "SDL_GetStringProperty",
            "SDL_GetNumberProperty",
            "SDL_GetFloatProperty",
            "SDL_GetBooleanProperty",
            "SDL_ClearProperty",
            "SDL_EnumerateProperties",
            "SDL_DestroyProperties",
        ],
        "SDL.Raw.Process": [
            "SDL_Process",
            "SDL_ProcessIO",
            "SDL_PROP_PROCESS_CREATE_ARGS_POINTER",
            "SDL_PROP_PROCESS_CREATE_ENVIRONMENT_POINTER",
            "SDL_PROP_PROCESS_CREATE_WORKING_DIRECTORY_STRING",
            "SDL_PROP_PROCESS_CREATE_STDIN_NUMBER",
            "SDL_PROP_PROCESS_CREATE_STDIN_POINTER",
            "SDL_PROP_PROCESS_CREATE_STDOUT_NUMBER",
            "SDL_PROP_PROCESS_CREATE_STDOUT_POINTER",
            "SDL_PROP_PROCESS_CREATE_STDERR_NUMBER",
            "SDL_PROP_PROCESS_CREATE_STDERR_POINTER",
            "SDL_PROP_PROCESS_CREATE_STDERR_TO_STDOUT_BOOLEAN",
            "SDL_PROP_PROCESS_CREATE_BACKGROUND_BOOLEAN",
            "SDL_PROP_PROCESS_CREATE_CMDLINE_STRING",
            "SDL_PROP_PROCESS_PID_NUMBER",
            "SDL_PROP_PROCESS_STDIN_POINTER",
            "SDL_PROP_PROCESS_STDOUT_POINTER",
            "SDL_PROP_PROCESS_STDERR_POINTER",
            "SDL_PROP_PROCESS_BACKGROUND_BOOLEAN",
            "SDL_CreateProcess",
            "SDL_CreateProcessWithProperties",
            "SDL_GetProcessProperties",
            "SDL_ReadProcess",
            "SDL_GetProcessInput",
            "SDL_GetProcessOutput",
            "SDL_KillProcess",
            "SDL_WaitProcess",
            "SDL_DestroyProcess",
        ],
    },
    "package_overrides": {
        "SDL.Raw.Main": {"preelaborate": False},
    },
    "bitflag_constant_names": {},
    "bitflag_policy": {
        "default": "integer_subtype_and_constants",
        "enum_allowlist": set(),
        "symbol_policies": {},
    },
    "enum_policy": {
        "default": "enum_with_representation",
        "integer_subtype_allowlist": {
            "SDL_PixelFormat",
            "SDL_Colorspace",
        },
        "symbol_policies": {},
    },
    "enum_integer_type_overrides": {
        "SDL_PixelFormat": "Interfaces.Unsigned_32",
        "SDL_Colorspace": "Interfaces.Unsigned_32",
    },
}


_HEADER_STEM_OVERRIDES = {
    "asyncio": "AsyncIO",
    "gpu": "GPU",
    "iostream": "IOStream",
    "utf8": "UTF_8",
}

_TOKEN_OVERRIDES = {
    "gdk": "GDK",
    "gpu": "GPU",
    "io": "IO",
    "utc": "UTC",
    "utf": "UTF",
}

_IDENTIFIER_SPLIT_REGEX = re.compile(
    r"[A-Z]+(?=[A-Z][a-z]|\d|_|$)|[A-Z]?[a-z]+|\d+"
)


def header_basename(header: str | None) -> str | None:
    if header is None:
        return None

    return os.path.basename(header)


def is_support_header(header: str | None) -> bool:
    base = header_basename(header)
    return base in ADA_CONFIG["support_headers"]


def is_deferred_header(header: str | None) -> bool:
    base = header_basename(header)
    return base in ADA_CONFIG["deferred_headers"]


def header_to_package_name(header: str | None) -> str | None:
    base = header_basename(header)
    if base is None:
        return None

    header_packages = ADA_CONFIG["header_packages"]
    if base in header_packages:
        return header_packages[base]

    if not base.endswith(".h"):
        return None

    stem = base[:-2]
    if stem == "SDL":
        return "SDL.Raw"

    if stem.startswith("SDL_"):
        stem = stem[4:]

    if stem in _HEADER_STEM_OVERRIDES:
        suffix = _HEADER_STEM_OVERRIDES[stem]
    else:
        suffix = "".join(
            _TOKEN_OVERRIDES.get(token, token.capitalize())
            for token in stem.split("_")
            if token
        )

    return f"SDL.Raw.{suffix}"


def c_symbol_to_ada_identifier(name: str) -> str:
    symbol_names = ADA_CONFIG["symbol_ada_names"]
    if name in symbol_names:
        return sanitize_ada_identifier(symbol_names[name])

    if name.startswith("SDL_"):
        name = name[4:]

    parts = []
    for chunk in filter(None, name.split("_")):
        parts.extend(_IDENTIFIER_SPLIT_REGEX.findall(chunk))

    if not parts:
        return sanitize_ada_identifier(name)

    normalized = []
    for part in parts:
        lowered = part.lower()
        normalized.append(_TOKEN_OVERRIDES.get(lowered, part.capitalize()))

    return sanitize_ada_identifier("_".join(normalized))


def sanitize_ada_identifier(name: str) -> str:
    if name.lower() not in _ADA_RESERVED_WORDS:
        return name

    replacements = ADA_CONFIG.get("reserved_identifier_replacements", {})
    replacement = replacements.get(name.lower())
    if replacement is not None:
        return replacement

    return f"{name}_Value"


def package_to_output_file(package_name: str) -> str:
    return f"{package_name.lower().replace('.', '-')}.ads"
