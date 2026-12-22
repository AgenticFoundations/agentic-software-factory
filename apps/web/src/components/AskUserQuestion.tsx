import type { ToolCallMessagePartProps } from "@assistant-ui/react";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import CircularProgress from "@mui/material/CircularProgress";
import FormControl from "@mui/material/FormControl";
import FormControlLabel from "@mui/material/FormControlLabel";
import FormGroup from "@mui/material/FormGroup";
import FormLabel from "@mui/material/FormLabel";
import Paper from "@mui/material/Paper";
import Radio from "@mui/material/Radio";
import RadioGroup from "@mui/material/RadioGroup";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import type { JSX, ReactNode } from "react";
import { type Control, Controller, useForm, useWatch } from "react-hook-form";

import type { AskUserResponse, Question } from "@/api/generated/runtime";
import { AskUserRequest } from "@/api/generated/runtime.zod";
import {
  answerOf,
  draftKey,
  type Drafts,
  emptyDrafts,
  isAnswered,
  toResponse,
} from "@/components/askUserAnswers";

interface Choice {
  readonly value: string;
  readonly label: ReactNode;
}

function choicesOf(question: Question): Choice[] {
  return question.options.map((option) => ({
    value: option.label,
    label: (
      <span className="flex flex-col py-0.5">
        <Typography variant="body2">{option.label}</Typography>
        {(option.description ?? "") !== "" && (
          <Typography variant="caption" color="textSecondary">
            {option.description}
          </Typography>
        )}
      </span>
    ),
  }));
}

function Choices({
  question,
  name,
  control,
}: {
  readonly question: Question;
  readonly name: string;
  readonly control: Control<Drafts>;
}): JSX.Element {
  const own = useWatch({ control, name: `${name}.own` });
  // An answer in the user's own words replaces the options.
  const isDisabled = own.trim() !== "";
  const choices = choicesOf(question);
  return (
    <Controller
      control={control}
      name={`${name}.picked`}
      render={({ field }) =>
        question.multi_select === true ? (
          <FormGroup>
            {choices.map(({ value, label }) => (
              <FormControlLabel
                key={value}
                label={label}
                disabled={isDisabled}
                control={
                  <Checkbox
                    size="small"
                    checked={field.value.includes(value)}
                    onChange={(event) => {
                      field.onChange(
                        event.target.checked
                          ? [...field.value, value]
                          : field.value.filter((pick) => pick !== value),
                      );
                    }}
                  />
                }
              />
            ))}
          </FormGroup>
        ) : (
          <RadioGroup
            value={field.value[0] ?? ""}
            onChange={(event) => {
              field.onChange([event.target.value]);
            }}
          >
            {choices.map(({ value, label }) => (
              <FormControlLabel
                key={value}
                value={value}
                label={label}
                disabled={isDisabled}
                control={<Radio size="small" />}
              />
            ))}
          </RadioGroup>
        )
      }
    />
  );
}

function QuestionForm({
  questions,
  onAnswer,
}: {
  readonly questions: readonly Question[];
  readonly onAnswer: (response: AskUserResponse) => void;
}): JSX.Element {
  const { control, handleSubmit } = useForm<Drafts>({
    defaultValues: emptyDrafts(questions),
  });
  const drafts = useWatch({ control });
  // Drafts exist for every question from the start, so checking them all checks every question.
  const isComplete = Object.values(drafts).every((draft) => isAnswered(draft));
  return (
    <form
      className="flex flex-col gap-2"
      onSubmit={(event) => {
        void handleSubmit((values) => {
          onAnswer(toResponse(questions, values));
        })(event);
      }}
    >
      {questions.map((question, index) => (
        <FormControl key={question.header} component="fieldset">
          <FormLabel component="legend">
            <Typography variant="overline" color="textSecondary">
              {question.header}
            </Typography>
            <Typography variant="body2" color="textPrimary">
              {question.question}
            </Typography>
          </FormLabel>
          <Choices
            question={question}
            name={draftKey(index)}
            control={control}
          />
          <Controller
            control={control}
            name={`${draftKey(index)}.own`}
            render={({ field }) => (
              <TextField
                {...field}
                size="small"
                placeholder="Or answer in your own words"
                slotProps={{
                  htmlInput: {
                    "aria-label": `Your own answer to ${question.header}`,
                  },
                }}
              />
            )}
          />
        </FormControl>
      ))}
      <div className="flex justify-end gap-1">
        <Button
          size="small"
          onClick={() => {
            onAnswer({ answers: [], cancelled: true });
          }}
        >
          Skip
        </Button>
        <Button
          type="submit"
          size="small"
          variant="contained"
          disabled={!isComplete}
        >
          Send answers
        </Button>
      </div>
    </form>
  );
}

function Answers({
  questions,
  result,
}: {
  readonly questions: readonly Question[];
  readonly result: unknown;
}): JSX.Element {
  return (
    <dl className="flex flex-col gap-1">
      {questions.map((question) => (
        <div key={question.header}>
          <Typography component="dt" variant="body2" color="textSecondary">
            {question.question}
          </Typography>
          <Typography component="dd" variant="body2">
            {answerOf(result, question.header)}
          </Typography>
        </div>
      ))}
    </dl>
  );
}

export function AskUserQuestion({
  args,
  result,
  status,
  addResult,
}: ToolCallMessagePartProps): JSX.Element {
  // Arguments stream in as the model writes them; they are questions only once they fit the format.
  const request = AskUserRequest.safeParse(args);
  const questions = request.success ? request.data.questions : [];
  let body: JSX.Element;
  if (result !== undefined || status.type === "incomplete") {
    body = <Answers questions={questions} result={result} />;
  } else if (status.type === "requires-action") {
    body = <QuestionForm questions={questions} onAnswer={addResult} />;
  } else {
    // Still streaming, or streamed but the turn hasn't ended yet.
    body = (
      <div className="flex items-center gap-1">
        <CircularProgress size={16} aria-hidden="true" />
        <Typography variant="body2" color="textSecondary">
          Preparing questions
        </Typography>
      </div>
    );
  }
  return (
    <Paper
      variant="outlined"
      component="section"
      aria-label="Questions for you"
      className="p-2"
    >
      {body}
    </Paper>
  );
}
