import TextField, { type TextFieldProps } from "@mui/material/TextField";
import type { JSX } from "react";
import { Controller, useFormContext } from "react-hook-form";

// Controlled, so a form reset also updates MUI's label and multiline height.
export function FormTextField({
  name,
  helperText,
  ...properties
}: Omit<TextFieldProps, "name"> & { readonly name: string }): JSX.Element {
  const { control } = useFormContext();
  return (
    <Controller
      name={name}
      control={control}
      render={({ field: { ref, ...field }, fieldState }) => (
        <TextField
          {...properties}
          {...field}
          onChange={(event) => {
            const { value } = event.target;
            // Number fields hold numbers, so retyping the saved value isn't counted as an edit.
            field.onChange(
              value !== "" && properties.type === "number"
                ? Number(value)
                : value,
            );
          }}
          inputRef={ref}
          error={fieldState.invalid}
          helperText={fieldState.error?.message ?? helperText}
        />
      )}
    />
  );
}
